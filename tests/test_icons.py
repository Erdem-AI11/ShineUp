"""The icon library: every drawing opens, words find it, and an icon behaves like any other object.
Run: python tests/test_icons.py, or pytest."""
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import app.core as core  # noqa: E402

room = Path(tempfile.mkdtemp())
core.PROJECTS_DIR = room / "projects"
core.PROJECTS_DIR.mkdir()
core.SETTINGS_FILE = room / "settings.json"
core.SETTINGS_FILE.write_text(json.dumps({"language": "tr"}))
core.USER_DATA_DIR = room
app = QApplication.instance() or QApplication([])
import app.widgets.notifications as notes  # noqa: E402
from app.window.main_window import StageOne  # noqa: E402

notes.store().save = lambda: None
window = StageOne(None)
window.recovery_dir = room
window.show()
from app import icon_library as library  # noqa: E402

core.set_ui_language("tr")


def fresh():
    window.start_blank_slide()
    window.close_look_drawers()
    canvas = window.slide_canvas
    canvas.items.clear()
    canvas.selected = -1
    window.open_icon_drawer()
    window.icon_weight = 100
    window.icon_picker.field.clear()
    window.icon_picker.looks.button(0).click()
    return canvas


def test_the_library_is_whole():
    icons = library.library()["icons"]
    assert len(icons) > 5000 and not any(name.startswith("brand-") for name in icons)
    for title, names in library.sections():
        assert title in core.LANGUAGE_TABLE, title
        assert all(name in icons for name in names), title
    from app.widgets.icon_picker import SUBJECTS
    assert {title for title, _sign in SUBJECTS} <= {title for title, _names in library.sections()}
    assert all(sign in icons for _title, sign in SUBJECTS)


def test_every_drawing_opens_inside_its_square():
    for name in library.library()["icons"]:
        for filled in (False, True):
            lines, solid = library.drawing(name, filled)
            box = lines.boundingRect().united(solid.boundingRect())
            assert not box.isEmpty() or box.width() + box.height() > 0, name
            assert -1 <= box.left() and box.right() <= 25 and -1 <= box.top() and box.bottom() <= 25, (name, box)


def test_words_find_it():
    for asked, name in (("güneş", "sun"), ("GUNES", "sun"), ("okul", "school"), ("kalp", "heart"), ("satranç", "chess"),
                        ("deney tüpü", "test-pipe"), ("ağaç", "tree"), ("rocket", "rocket"), ("İnek", None)):
        found = library.search(asked, "tr")
        assert name is None or name in found[:3], (asked, found[:5])
    assert library.search("sun", "de")[0] == "sun" and not library.search("xyzq", "tr") and not library.search("  ", "tr")
    assert all(library.has_filled(name) for name in library.search("kalp", "tr", True))
    assert library.title("sun", "tr") == "Güneş" and library.title("sun", "en") == "Sun"


def test_a_click_puts_it_on_the_slide_in_the_themes_colour():
    canvas = fresh()
    window.icon_picker.field.setText("roket")
    QTest.keyClick(window.icon_picker.field, Qt.Key.Key_Return)
    item = canvas.items[-1]
    assert item["icon"] == "rocket" and item["color"] == window.icon_colour() and canvas.selected == len(canvas.items) - 1
    assert abs(item["x"] + item["w"] / 2 - canvas.slide_w / 2) < 1
    assert window.settings["recent_icons"][0] == "rocket"
    canvas.undo()
    assert not canvas.items


def test_it_is_dropped_where_it_is_let_go():
    from PySide6.QtCore import QMimeData
    from PySide6.QtGui import QDropEvent
    canvas = fresh()
    mime = QMimeData()
    mime.setData(library.MIME, b"heart")
    spot = QPointF(canvas.width() / 4, canvas.height() / 4)
    canvas.dropEvent(QDropEvent(spot, Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    item = canvas.items[-1]
    assert item["icon"] == "heart" and abs(item["x"] + item["w"] / 2 - canvas.slide_w / 4) < 2
    mime.setData(library.MIME, b"no such icon")
    canvas.dropEvent(QDropEvent(spot, Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    assert len(canvas.items) == 1


def test_thickness_and_another_icon_in_its_place():
    canvas = fresh()
    window.icon_picker.take("star")
    item = canvas.items[-1]
    thin = library.item_path(item).toFillPolygon().boundingRect()
    window.icon_panel.weight.valueChanged.emit(160)
    assert item["icon_weight"] == 160 and library.item_path(item).boundingRect().width() > thin.width()
    middle = item["x"] + item["w"] / 2
    window.change_icon()
    window.icon_picker.take("heart")
    assert len(canvas.items) == 1 and item["icon"] == "heart" and abs(item["x"] + item["w"] / 2 - middle) < .01
    canvas.selected = -1
    canvas.selectionChanged.emit(-1)
    window.icon_picker.take("sun")
    assert len(canvas.items) == 2


def test_taken_hold_of_between_its_lines_and_never_squashed():
    from app.graphics import vector_hit
    canvas = fresh()
    window.icon_picker.take("square")
    item = canvas.items[-1]
    assert vector_hit(item, item["x"] + item["w"] / 2, item["y"] + item["h"] / 2) and canvas.keeps_shape(item)


def test_only_the_same_icon_stays_in_morph():
    from app.morph import pairs
    canvas = fresh()
    for name in ("sun", "moon", "heart"):
        window.icon_picker.take(name)
    first = [dict(item) for item in canvas.items]
    second = [dict(first[2], x=10), dict(first[0], x=700)]
    assert sorted(tuple(pair) for pair in pairs(first, second, False)) == [(0, 1), (2, 0)]


def test_saved_and_powerpoint_and_back():
    import shine_export
    import shine_import
    canvas = fresh()
    window.icon_picker.take("rocket")
    canvas.items[-1].update(rotation=30, icon_weight=140)
    window.icon_picker.looks.button(1).click()
    window.icon_picker.take("heart")
    window.capture_design_page()
    page = window.design_pages[window.design_index]
    kept = json.loads(json.dumps(window.snapshot_page(page)))["items"]
    assert [(i["icon"], i["icon_style"], i["icon_weight"]) for i in kept] == [("rocket", "outline", 140), ("heart", "filled", 100)]
    pictures = shine_export.write_presentation(room / "icons.pptx", window.design_pages, lambda *_: (None, 0, 0, 0, 0),
                                               lambda item: (24, QColor("black")))
    assert not pictures
    from pptx import Presentation
    shapes = list(Presentation(room / "icons.pptx").slides[window.design_index].shapes)
    assert len(shapes) == 2 and all(b"custGeom" in __import__("lxml.etree").etree.tostring(s._element) for s in shapes)
    pages = shine_import.read_presentation(str(room / "icons.pptx"))
    pages = pages[0] if isinstance(pages, tuple) else pages
    back = pages[window.design_index]["items"]
    for one, other in zip(kept, back, strict=True):
        assert all(one[key] == other[key] for key in ("shape", "icon", "icon_style", "icon_weight"))
        assert abs(one["w"] - other["w"]) <= 1 and QColor(one["color"]).name() == QColor(other["color"]).name()
        assert abs(one.get("rotation", 0) - other.get("rotation", 0)) < .2


def test_an_unknown_icon_is_an_empty_tile():
    assert not library.item_path({"shape": "icon", "icon": "from-a-later-version", "x": 0, "y": 0, "w": 50, "h": 50}).isEmpty()


def test_the_drawer_closes_and_the_button_follows():
    fresh()
    button = window.insert_buttons["icon"]
    assert window.icon_drawer.isVisible() and button.isChecked()
    window.choose_shape_animation()
    assert not window.icon_drawer.isVisible() and not button.isChecked()
    button.click()
    assert window.icon_drawer.isVisible() and button.isChecked()
    QTest.keyClick(window.icon_picker.field, Qt.Key.Key_Escape)
    assert not window.icon_drawer.isVisible() and not button.isChecked()


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
    sys.stdout.flush()
    os._exit(0)
