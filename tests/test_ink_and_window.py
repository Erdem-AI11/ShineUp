"""Signature and calligraphy pens, the held object's position label, and the light autosave.
Run: python tests/test_ink_and_window.py, or pytest."""
import json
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

from app.ink_shape import LiveInk, saved_outline  # noqa: E402
from app.widgets.canvas import SlideCanvas  # noqa: E402
from app.window.recovery import json_pieces  # noqa: E402
from app.window.signatures import normalized_signature, signature_item  # noqa: E402


def wave(count):
    return [(100 + i * 1.5, 200 + 60 * math.sin(i / 9)) for i in range(count)]


def canvas():
    view = SlideCanvas()
    view.setMinimumSize(1, 1)
    view.setMaximumSize(9999, 9999)
    view.resize(960, 540)
    view.show()
    app.processEvents()
    return view


def mouse(view, kind, x, y, button=Qt.MouseButton.LeftButton, held=Qt.MouseButton.LeftButton):
    spot = QPointF(x, y)
    app.sendEvent(view, QMouseEvent(kind, spot, spot, button, held, Qt.KeyboardModifier.NoModifier))


def test_a_long_line_only_shapes_its_end():
    points = wave(900)
    ink = LiveInk("signature", 4)
    for count in range(2, len(points)):
        ink.grow(points[:count], max(1, count - 2))
    assert len(ink.points) - ink.done < 30
    assert ink.tip_bounds().width() < 60


def test_signature_grows_with_its_line_and_keeps_its_shape():
    signature = normalized_signature([wave(200)], "#1b2f5e")
    for handle in ("se", "nw", "e", "s"):
        view = canvas()
        item = signature_item(signature)
        view.items, view.selected = [item], 0
        width, height, line = item["w"], item["h"], item["thickness"]
        x, y = view.get_resize_handles(item)[handle]
        away = -40 if handle == "nw" else 40
        mouse(view, QEvent.Type.MouseButtonPress, x, y)
        mouse(view, QEvent.Type.MouseMove, x + away, y + away, Qt.MouseButton.NoButton)
        mouse(view, QEvent.Type.MouseButtonRelease, x + away, y + away, held=Qt.MouseButton.NoButton)
        item = view.items[0]
        size = item["w"] / width
        assert size > 1.05
        assert abs(item["h"] / height - size) < 1e-6 and abs(item["thickness"] / line - size) < 1e-6


def test_moving_or_growing_reuses_the_outline():
    item = signature_item(normalized_signature([wave(200)], "#1b2f5e"))
    first, _ = saved_outline(item, item["thickness"])
    bigger = {**item, "x": 5, **{key: item[key] * 1.2 for key in ("w", "h", "thickness")}}
    again, size = saved_outline(bigger, bigger["thickness"])
    assert again is first and abs(size - 1.2) < 1e-6


def test_position_label_sits_at_the_held_object():
    view = canvas()
    view.add_shape("rectangle", 300, 200, 240, 120)
    view.selected = 0
    seen = []
    view.draw_badge = lambda painter, label, near=None, corner=None: seen.append((label, corner))
    mouse(view, QEvent.Type.MouseButtonPress, 420, 260)
    mouse(view, QEvent.Type.MouseMove, 440, 280, Qt.MouseButton.NoButton)
    mouse(view, QEvent.Type.MouseMove, 377, 293, Qt.MouseButton.NoButton)
    view.grab()
    item, (_, corner) = view.items[0], seen[-1]
    assert abs(corner.right() - item["x"] - item["w"]) < .01 and abs(corner.top() - item["y"]) < .01


def test_json_pieces_read_back_the_same():
    data = {"title": "Ders “1”", "pages": [{"background_image": "QUJD" * 3000, "notes": "\"ğü\\\n" * 2000},
                                          {"background_image": "WFla" * 3000, "items": [(1, 2)]}]}
    read = json.loads(b"".join(json_pieces(data, str)).decode("utf-8"))
    assert read == json.loads(json.dumps(data))


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
