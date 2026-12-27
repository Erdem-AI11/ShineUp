"""Morph pairs: an object made to go on to the next slide, its tag, its settings, and what flows.
Run: python tests/test_morph_pairs.py, or pytest."""
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMenu  # noqa: E402

import app.core as core  # noqa: E402

room = Path(tempfile.mkdtemp())
core.PROJECTS_DIR = room / "projects"
core.PROJECTS_DIR.mkdir()
core.SETTINGS_FILE = room / "settings.json"
core.SETTINGS_FILE.write_text(json.dumps({"language": "en"}))
core.USER_DATA_DIR = room
app = QApplication.instance() or QApplication([])
import app.widgets.notifications as notes  # noqa: E402
from app.window.main_window import StageOne  # noqa: E402

notes.store().save = lambda: None
window = StageOne(None)
window.recovery_dir = room
window.show()
QTest.qWait(400)                 # the first page has opened


def deck(count=4):
    window.start_blank_slide()
    for _ in range(count - 1):
        window.insert_design_page()
    for number, page in enumerate(window.design_pages):
        page["speaker_notes"] = str(number)
    window.switch_design_page(0)


def names():
    return [page.get("speaker_notes") for page in window.design_pages]


def square(**more):
    return {"type": "shape", "shape": "square", "x": 100, "y": 120, "w": 120, "h": 120, "color": QColor("#e4572e"), "opacity": 100,
            "text": "", "font": 24, **more}


def menu_of(index=0):
    """The entries a right click on the object offers, by name; the pair's own under "Morph pair"."""
    import app.widgets.canvas as module
    seen, real = {}, module.presentation_menu

    class Menu(QMenu):
        def exec(self, *_):
            seen.update({a.text().split("\t")[0]: a for a in self.actions() if a.text()})
            seen["kept"] = self
    module.presentation_menu = Menu
    try:
        window.slide_canvas.open_item_menu(150, 150, QPoint(0, 0), index)
    finally:
        module.presentation_menu = real
    return seen


def inside(entries):
    return {a.text(): a for a in entries["Morph pair"].menu().actions() if a.text()}


def pair():
    deck(3)
    canvas = window.slide_canvas
    canvas.items = [square()]
    canvas.set_selection([0])
    menu_of()["Morph to the next slide"].trigger()
    return canvas


def test_the_object_goes_on_to_the_next_slide():
    canvas = pair()
    assert window.design_index == 1 and len(canvas.items) == 1 and canvas.selected == 0
    page = window.design_pages[1]
    assert page["transition"] == "morph" and page["morph_only"]
    assert canvas.items[0]["morph_id"] == window.design_pages[0]["items"][0]["morph_id"]
    assert canvas.pair_tag() is not None
    canvas.undo()
    assert not canvas.items and canvas.pair_tag() is None


def test_only_where_there_is_a_next_slide():
    deck(2)
    window.switch_design_page(1)
    window.slide_canvas.items = [square()]
    window.slide_canvas.set_selection([0])
    entries = menu_of()
    assert "Morph to the next slide" not in entries and "Morph pair" not in entries
    window.switch_design_page(0)
    window.slide_canvas.items = [square()]
    window.slide_canvas.set_selection([0])
    assert "Morph to the next slide" in menu_of() and window.slide_canvas.pair_tag() is None
    window.design_pages[1]["skipped"] = True
    assert "Morph to the next slide" not in menu_of()


def test_both_have_the_settings():
    canvas = pair()
    entries = menu_of()
    assert "Morph to the next slide" in entries                    # it can go on once more
    mine = inside(entries)
    assert list(mine) == ["Go to the pair on slide 1", "Fast", "Normal speed", "Slow", "Separate the pair"]
    mine["Slow"].trigger()
    assert window.design_pages[1]["morph_ms"] == 1600
    mine["Go to the pair on slide 1"].trigger()
    assert window.design_index == 0 and canvas.selected == 0 and canvas.pair_tag() is not None
    entries = menu_of()
    mine = inside(entries)
    assert "Morph to the next slide" not in entries and "Go to the pair on slide 2" in mine and mine["Slow"].isChecked()
    mine["Separate the pair"].trigger()
    assert canvas.pair_tag() is None and window.design_pages[1]["transition"] == "none"
    assert "morph_only" not in window.design_pages[1]
    canvas.undo()
    assert canvas.items[0].get("morph_id")


def test_a_copy_is_nobodys_pair():
    canvas = pair()
    canvas.duplicate_selected()
    assert len(canvas.items) == 2 and "morph_id" not in canvas.items[1]


def test_a_click_on_the_tag_opens_the_settings():
    import app.widgets.canvas as module
    canvas, seen, real = pair(), [], module.presentation_menu

    class Menu(QMenu):
        def exec(self, *_):
            seen.extend(a.text() for a in self.actions() if a.text())
    module.presentation_menu = Menu
    try:
        spot = canvas.pair_tag()[0].center()
        at = QPointF(spot.x() * canvas.width() / canvas.slide_w, spot.y() * canvas.height() / canvas.slide_h).toPoint()
        QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at)
    finally:
        module.presentation_menu = real
    assert "Separate the pair" in seen and canvas.selected == 0
    canvas.grab()


def test_only_pairs_flow():
    from app.morph import length_of, pairs
    words = {"type": "text", "text": "Same words", "x": 0, "y": 0, "w": 300, "h": 50, "font": 30, "color": QColor("#000000")}
    old = [words, square(morph_id="a"), square(x=500)]
    new = [{**words, "x": 200}, square(x=500), square(x=600, shape="star", morph_id="a")]
    assert sorted(pairs(old, new, only=True)) == [(1, 2), (2, 1)]
    assert sorted(pairs(old, new)) == [(0, 0), (1, 2), (2, 1)]
    assert length_of({}) == 900 and length_of({"morph_ms": 1600}) == 1600 and length_of({"morph_ms": "x"}) == 900


def test_choosing_morph_for_the_slide_makes_all_flow():
    pair()
    seen, real = [], None
    import app.window.editor_deck as editor
    real = editor.presentation_menu

    class Menu(QMenu):
        def exec(self, *_):
            seen.extend(a for a in self.actions() if a.text() == "Morph")
            seen[0].trigger()
    editor.presentation_menu = Menu
    try:
        window.open_transition_menu()
    finally:
        editor.presentation_menu = real
    assert window.design_pages[1]["transition"] == "morph" and "morph_only" not in window.design_pages[1]


def test_it_is_saved_and_goes_to_powerpoint():
    pair()
    window.design_pages[1]["morph_ms"] = 500
    window.capture_design_page()
    kept = json.loads(json.dumps([window.page_metadata(page) | window.snapshot_page(page) for page in window.design_pages]))
    assert kept[1]["morph_only"] and kept[1]["morph_ms"] == 500
    assert kept[0]["items"][0]["morph_id"] == kept[1]["items"][0]["morph_id"]
    import shine_export
    import shine_video
    from pptx import Presentation
    shine_export.write_presentation(room / "pair.pptx", window.design_pages, lambda *_: None, lambda item: (24, QColor("black")))
    slides = Presentation(room / "pair.pptx").slides
    assert slides[0].shapes[0].name == slides[1].shapes[0].name and slides[1].shapes[0].name.startswith("!!")
    plan = shine_video.plan(window.design_pages, 1)
    assert shine_video.timeline(plan, 10)[0][1][0] == 5


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
    sys.stdout.flush()
    os._exit(0)
