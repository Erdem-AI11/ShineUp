"""The name wheel: names, a fair choice, the turn, and tapping it in a show."""
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app.core as core                                                    # noqa: E402

ROOT = Path(tempfile.mkdtemp())
core.PROJECTS_DIR, core.USER_DATA_DIR, core.SETTINGS_FILE = ROOT / "p", ROOT, ROOT / "s.json"
core.PROJECTS_DIR.mkdir()

import random                                                              # noqa: E402
from types import SimpleNamespace                                          # noqa: E402

from PySide6.QtCore import QObject, QRectF                                 # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter                         # noqa: E402
from PySide6.QtWidgets import QApplication                                 # noqa: E402

app = QApplication([])
from app.wheel import COLORS, MOST_NAMES, SECONDS, Spin, WheelHub, clean_names, new_wheel, paint_wheel, slice_color   # noqa: E402


class Clock:
    t = 0.0

    def __call__(self):
        return self.t


def under_pointer(spin):
    """The name the pointer (on the right) really stands on."""
    step = 360 / len(spin.left)
    return spin.left[int((-spin.angle % 360) // step)]


# Names: a pasted list, empty lines, cells side by side.
assert clean_names(" Ada \r\n\r\nBerk\tCan\n  \nCeren") == ["Ada", "Berk Can", "Ceren"]
assert len(clean_names([str(n) for n in range(500)])) == MOST_NAMES
assert clean_names(None) == []

# Neighbours never share a colour, the last and the first neither.
for count in range(2, 101):
    used = [slice_color(COLORS, n, count) for n in range(count)]
    assert all(used[n] != used[(n + 1) % count] for n in range(count)), count

# The wheel stops with the chosen name under the pointer, and nobody comes twice in a round.
for count in (1, 2, 3, 7, 30, 100):
    names, clock = [f"N{n}" for n in range(count)], Clock()
    spin = Spin(new_wheel(names, 0, 0, 500), clock, random.Random(count))
    for _round in range(2):
        seen = []
        for _ in names:
            assert spin.spin() and not spin.spin()
            clock.t += SECONDS / 2
            assert not spin.step() and spin.winner is None
            clock.t += SECONDS
            assert spin.step() and spin.winner == under_pointer(spin)
            seen.append(spin.winner)
        assert sorted(seen) == sorted(names)

# The same name written twice is two chances; both are taken out one by one.
clock = Clock()
spin = Spin(new_wheel(["Ada", "Ada", "Can"], 0, 0, 500), clock, random.Random(1))
drawn = []
for _ in range(3):
    spin.spin()
    clock.t += 9
    spin.step()
    drawn.append(spin.winner)
assert sorted(drawn) == ["Ada", "Ada", "Can"]

# Fair: with the names staying on, each comes about equally often.
item = new_wheel(list("ABCDE"), 0, 0, 500)
item["remove"] = False
spin, count = Spin(item, clock, random.Random(5)), Counter()
for _ in range(5000):
    spin.spin()
    clock.t += 9
    spin.step()
    count[spin.winner] += 1
assert all(850 < count[name] < 1150 for name in "ABCDE") and len(spin.left) == 5

# In a show: only a tap on the round wheel turns it, it rings once, and it is remembered on its slide.
rings, drawings, told = [], [], []
renderer = SimpleNamespace(items=[{"type": "text"}, new_wheel(["Ada", "Berk", "Can"], 100, 100, 400)], wheels={})
owner = QObject()
hub = WheelHub(renderer, drawings.append, lambda: told.append(1), owner, clock, random.Random(2), lambda: rings.append(1))
hub.enter("a", renderer.items)
assert hub.at(300, 300) == 1 and hub.at(105, 105) is None and hub.at(900, 300) is None
assert hub.spin(1) and hub.moving() and hub.timer.isActive() and not hub.spin(1)
clock.t += 1
hub.tick()
assert renderer.wheels[1]["moving"] and drawings[-1] == [renderer.items[1]]
clock.t += 9
hub.tick()
winner = renderer.wheels[1]["winner"]
assert winner and rings == [1] and not hub.timer.isActive()
hub.enter("b", [])
assert renderer.wheels == {}
hub.enter("a", renderer.items)
assert renderer.wheels[1]["winner"] == winner
hub.spin()
hub.enter("a", renderer.items)                       # the slide drawn again while it turns
assert hub.moving() and hub.timer.isActive() and len(renderer.wheels[1]["names"]) == 2
hub.enter("b", [])                                   # left while turning: decided when seen again, without a ring
hub.enter("a", renderer.items)
assert renderer.wheels[1]["winner"] and rings == [1]
hub.reset()
assert len(renderer.wheels[1]["names"]) == 3 and renderer.wheels[1]["winner"] is None
hub.close()

# Drawn at any size, empty, with very long names, and with colours that are none.
image = QImage(500, 500, QImage.Format.Format_ARGB32_Premultiplied)
for names in ([], ["A"], ["W" * 40] * 3, [str(n) for n in range(100)]):
    for side in (2, 30, 500):
        image.fill(QColor("#000000"))
        painter = QPainter(image)
        paint_wheel(painter, new_wheel(names, 0, 0, side, ["no colour"]), QRectF(0, 0, side, side),
                    {"names": names, "angle": 10, "winner": "Ada Lovelace " * 3, "moving": False} if side == 500 else None)
        painter.end()
assert image.pixelColor(250, 60) != QColor("#000000")

# The real editor: added, changed, undone, dressed by a theme, saved with the slide, tapped in a show.
from PySide6.QtCore import QPoint, QPointF, Qt                             # noqa: E402
from PySide6.QtTest import QTest                                           # noqa: E402
from app.window.main_window import StageOne                                # noqa: E402

window = StageOne(None)
window.recovery_dir = ROOT
window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
window.resize(1360, 820)
window.show()
window.start_blank_slide()
canvas = window.slide_canvas
canvas.items.clear()
from PySide6.QtCore import QTimer                                         # noqa: E402


def fill():
    """What a teacher does in the window: writes the names, tries the wheel, adds it."""
    dialog = window._wheel_window
    assert not dialog.finish.isEnabled()
    dialog.names.setPlainText("Ada\n\nBerk\nCan")
    dialog.switches["sound"].setChecked(False)
    dialog.changed()
    dialog.view.spin()
    assert dialog.view.state.moving() and dialog.finish.isEnabled()
    dialog.finish.click()


QTimer.singleShot(50, fill)
assert window.add_canvas_wheel()                       # the real window, closed by its button
wheel = canvas.items[0]
assert wheel["type"] == "wheel" and window.settings["wheel_names"] == ["Ada", "Berk", "Can"] and not window.wheel_button.isHidden()
window.ask_wheel = lambda item, fresh: {"names": ["Ada", "Efe"], "remove": False, "sound": False}
assert window.edit_canvas_wheel() and canvas.items[0]["names"] == ["Ada", "Efe"]
window.undo_design()
assert canvas.items[0]["names"] == ["Ada", "Berk", "Can"]
from app.themes import THEMES, restyle_page                                # noqa: E402
window.capture_design_page()
page = window.design_pages[window.design_index]
import json                                                                # noqa: E402
back = window.unpack_page(json.loads(json.dumps(window.snapshot_page(page), default=window._json_value)))
assert back["items"][0]["names"] == ["Ada", "Berk", "Can"]

restyle_page(back, next(iter(THEMES)))
assert back["items"][0]["colors"] != list(COLORS)

import shine_export                                                        # noqa: E402
pictures = shine_export.write_presentation(ROOT / "w.pptx", [page], window.export_item_png, window.export_shape_caption)
from pptx import Presentation                                              # noqa: E402
assert [shape.shape_type.name for shape in Presentation(ROOT / "w.pptx").slides[0].shapes] == ["PICTURE"]

from app.widgets.solo_show import SoloShow                                 # noqa: E402
show = SoloShow(window, [page, {**page, "items": []}], 0)
show.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
show.resize(1280, 720)
show.show()
QTest.qWait(50)
hub, turns = show.wheels, []
hub.now = clock
for spin in hub.here.values():
    spin.now = clock
place = show.slide_rect()
middle = QPoint(round(place.center().x()), round(place.center().y()))
QTest.mouseClick(show, Qt.MouseButton.LeftButton, pos=middle)
assert hub.moving() and show.index == 0, "a tap on the wheel turns it and not the page"
QTest.mouseClick(show, Qt.MouseButton.LeftButton, pos=middle)
assert show.index == 0
clock.t += 9
hub.tick()
assert hub.here[0].winner in ("Ada", "Berk", "Can")
QTest.keyClick(show, Qt.Key.Key_S)
assert hub.moving()
QTest.keyClick(show, Qt.Key.Key_Right)
assert show.index == 1 and not hub.moving() and show.wheel_shown() is None
QTest.mouseClick(show, Qt.MouseButton.LeftButton, pos=middle)
show.done(0)
print("wheel ok")
sys.stdout.flush()
os._exit(0)
