"""The slide list: deleting a slide, bringing it back, and the menu of a slide.
Run: python tests/test_slide_list.py, or pytest."""
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QPoint, Qt  # noqa: E402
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


def test_a_slide_goes_and_comes_back():
    deck()
    window.delete_design_page(1)
    assert names() == ["0", "2", "3"] and window.design_index == 0 and window.slide_strip.count() == 3
    window.switch_design_page(2)
    window.delete_design_page()
    assert names() == ["0", "2"] and window.design_index == 1
    window.refresh_history_buttons()
    assert window.undo_button.isEnabled()
    window.undo_design()
    assert names() == ["0", "2", "3"] and window.design_index == 2
    window.undo_design()
    assert names() == ["0", "1", "2", "3"] and window.design_index == 1 and window.slide_strip.count() == 4
    assert not window.slide_to_bring_back()


def test_what_is_newer_is_undone_first():
    deck()
    window.slide_canvas.push_history()
    before = len(window.slide_canvas.undo_stack)
    window.delete_design_page(3)
    window.slide_canvas.push_history()
    window.undo_design()
    assert len(names()) == 3 and len(window.slide_canvas.undo_stack) == before
    window.undo_design()
    assert len(names()) == 4
    window.switch_design_page(0)
    assert len(window.slide_canvas.undo_stack) == before


def test_the_last_slide_stays():
    deck(1)
    window.delete_design_page()
    assert len(window.design_pages) == 1


def test_the_presentation_keeps_its_choices_without_its_first_slide():
    from app.show_timing import DECK_KEY, set_options, DEFAULTS
    deck(3)
    set_options(window.design_pages, {**DEFAULTS, "loop": True})
    window.delete_design_page(0)
    assert window.design_pages[0][DECK_KEY]["loop"]
    window.undo_design()
    assert window.design_pages[0][DECK_KEY]["loop"] and DECK_KEY not in window.design_pages[1]


def test_a_copy_has_no_bin_and_nothing_of_it_is_saved():
    deck(3)
    window.delete_design_page(2)
    window.duplicate_design_page(0)
    assert "bin" not in window.design_pages[1]
    json.dumps([window.page_metadata(page) | window.snapshot_page(page) for page in window.design_pages])


def test_the_keys_work_in_the_list():
    deck(3)
    window.pages.setCurrentWidget(window.create_page)
    window.activateWindow()
    window.slide_strip.setFocus()
    QTest.qWait(50)
    QTest.keyClick(window.slide_strip, Qt.Key.Key_Delete)
    assert names() == ["1", "2"]
    window.slide_strip.setFocus()
    QTest.keyClick(window.slide_strip, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert names() == ["0", "1", "2"]


def test_the_menu_has_it_all():
    deck(3)
    seen, grids = [], []
    import app.window.editor_deck as editor
    real = editor.presentation_menu

    class Menu(QMenu):
        def exec(self, *_):
            grids.append(getattr(self, "transition_grid", None)) if getattr(self, "transition_grid", None) else None
            seen.append([(a.text().split("\t")[0], a) for a in self.actions() if a.text()])

    editor.presentation_menu = Menu
    try:
        strip = window.slide_strip
        strip.doItemsLayout()
        window.open_slide_menu(strip.visualItemRect(strip.item(1)).center())
        entries = dict(seen[0])
        assert list(entries) == ["New slide", "Slides from another presentation", "Duplicate slide", "Duplicate with Morph", "Transition", "Slide music", "Slide settings", "Slide layout",
                                 "Skip in presentation", "Pin as reference", "Delete slide"]
        assert window.design_index == 1
        entries["Skip in presentation"].trigger()
        entries["Pin as reference"].trigger()
        assert window.design_pages[1]["skipped"] and window.design_pages[1]["reference"]
        entries["Duplicate with Morph"].trigger()
        assert [page.get("transition", "none") for page in window.design_pages] == ["none", "none", "morph", "none"]
        window.delete_design_page(2)
        entries["Delete slide"].trigger()
        assert names() == ["0", "2"]
        window.open_transition_menu()
        assert [name for name, _a in seen[1]][-1] == "Duplicate with Morph" and "morph" in grids[0].tiles
        window.open_slide_menu(QPoint(5, 100000))
        assert [name for name, _a in seen[2]] == ["New slide", "Slides from another presentation"]
    finally:
        editor.presentation_menu = real


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
    sys.stdout.flush()
    os._exit(0)
