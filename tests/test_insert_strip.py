"""The insert bar along the editor's foot, and the line round the open tab.

Run: python tests/test_insert_strip.py"""
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QPoint, QRect, Qt  # noqa: E402
from PySide6.QtGui import QFontMetricsF  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import app.core as core  # noqa: E402

room = Path(tempfile.mkdtemp())
core.PROJECTS_DIR = room / "projects"
core.PROJECTS_DIR.mkdir()
core.SETTINGS_FILE = room / "settings.json"
core.SETTINGS_FILE.write_text(json.dumps({"language": "tr", "animations_enabled": False}))
core.USER_DATA_DIR = room
app = QApplication.instance() or QApplication([])
import app.widgets.name_dialog as names  # noqa: E402
import app.widgets.notifications as notes  # noqa: E402
from app import design  # noqa: E402
from app.widgets.insert_strip import LETTERS  # noqa: E402
from app.window.main_window import StageOne  # noqa: E402

notes.store().save = lambda: None
names.ask_presentation_name = lambda *_, **__: "Deneme"
window = StageOne(None)
window.recovery_dir = room
window.show()
QTest.qWait(300)                         # the window opens its home page a moment after it shows
window.start_blank_slide()
QTest.qWait(200)
assert window.create_page.isVisible()
strip = window.insert_strip
LEFT = Qt.MouseButton.LeftButton


def wide(width):
    window.resize(width, 760)
    QTest.qWait(40)


def shown():
    return [tool for group in strip.groups for tool in group if not tool.isHidden()]


def test_every_name_is_whole_in_every_language_and_width():
    measure = QFontMetricsF(design.face(LETTERS)).horizontalAdvance
    for language in ("tr", "en", "de", "fr", "es", "it", "pt", "nl", "az", "ru", "pl", "id"):
        core.set_ui_language(language)
        for width in (1920, 1420, 1000):
            wide(width)
            tools = shown() + ([] if strip.more.isHidden() else [strip.more])
            boxes = [strip.place.geometry(), *(tool.geometry() for tool in tools), strip.zoom.geometry()]
            for one, two in zip(boxes, boxes[1:]):
                assert one.right() < two.left(), (language, width, one, two)
            assert strip.rect().contains(boxes[-1]) and strip.width() == window.create_page.width()
            for tool in tools:
                assert len(tool.lines) <= 2 and max(map(measure, tool.lines)) <= tool.width() - 6, (language, tool.text())
                assert " ".join(tool.lines) == tool.text()
            assert bool(strip.folded) == (not strip.more.isHidden())
            assert len(shown()) + len(strip.folded) == len(window.insert_buttons)
    core.set_ui_language("tr")
    wide(1920)
    assert not strip.folded


def test_more_holds_the_rest_and_uses_it():
    wide(1000)
    assert strip.folded
    pressed, enabled = [], window.shape_effect_button.isEnabled()
    strip.list.popup(strip.more.mapToGlobal(QPoint(0, -300)))
    actions = strip.list.actions()
    assert [action.text() for action in actions] == [tool.text() for tool in strip.folded]
    for action, tool in zip(actions, strip.folded):
        assert (action.menu() is tool.menu()) and action.isEnabled() == tool.isEnabled() and not action.icon().isNull()
        if tool is window.shape_effect_button:
            assert action.isEnabled() == enabled
    assert all(tool.pos() == strip.more.pos() for tool in strip.folded)
    wheel = window.insert_buttons["wheel"]
    wheel.clicked.disconnect()
    wheel.clicked.connect(lambda: pressed.append(1))
    actions[strip.folded.index(wheel)].trigger()
    assert pressed == [1]
    strip.list.close()
    # The menus still open from their own places once there is room again.
    wide(1920)
    button = window.insert_buttons["countdown"]
    menu = button.menu()
    assert menu is not None and not button.isHidden()
    menu.popup(button.mapToGlobal(QPoint(0, -200)))
    assert menu.isVisible() and menu.actions(), (menu.isVisible(), menu.actions())
    menu.close()


def test_a_tool_is_pressed_and_the_slides_place_has_room():
    window.slide_canvas.items.clear()
    QTest.mouseClick(window.insert_buttons["code"], LEFT)
    assert window.slide_canvas.items and window.slide_canvas.items[-1]["type"] == "code"
    before = strip.place.width()
    window.slide_position_label.setText("188 / 1888")
    QTest.qWait(60)
    label = window.slide_position_label
    assert strip.place.width() >= before and label.width() >= label.sizeHint().width()
    assert QRect(label.mapTo(strip, QPoint(0, 0)), label.size()).right() < window.insert_buttons["text"].x()
    window.refresh_slide_position()


def test_the_strip_reaches_both_edges_in_both_themes():
    for light in (True, False):
        window.theme_wants_light = lambda light=light: light
        window.apply_theme()
        QTest.qWait(40)
        c = design.tokens(strip)
        image = strip.grab().toImage()
        w, h = image.width(), image.height()
        for x in (0, w // 2, w - 1):
            assert image.pixelColor(x, 0).name() == c["rule"] and image.pixelColor(x, h - 1).name() == c["panel"], (light, x)
        end = strip.place.geometry()                       # the ends have no ground of their own
        assert image.pixelColor(end.left(), end.top()).name() == c["panel"]


def test_the_open_tab_has_one_line_all_the_way_round():
    tabs = window.workspace_tabs
    for light in (True, False):
        window.theme_wants_light = lambda light=light: light
        window.apply_theme()
        for index in (0, 1):
            tabs.blockSignals(True)
            tabs.setCurrentIndex(index)
            tabs.blockSignals(False)
            QTest.qWait(30)
            image, accent = tabs.grab().toImage(), design.tokens(tabs)["accent"]
            box = tabs.tabRect(index)
            left = box.left() + 1 + (tabs.FOOT if index == 0 else 0)
            right, middle, top = box.right() - 1, box.center().x(), 6
            near = lambda x, y: any(image.pixelColor(x + a, y + b).name() == accent for a in (-1, 0, 1) for b in (-1, 0, 1))
            for x, y in ((middle, top + 1), (left + 1, 20), (right - 1, 20), (left + 1, 26), (right - 1, 26),
                         (max(1, left - 5), tabs.height() - 2), (right + 5, tabs.height() - 2)):
                assert near(x, y), (light, index, x, y, image.pixelColor(x, y).name(), accent)
    tabs.setCurrentIndex(1)


if __name__ == "__main__":
    for name, check in list(globals().items()):
        if name.startswith("test_"):
            check()
            print("ok", name)
    sys.stdout.flush()
    os._exit(0)
