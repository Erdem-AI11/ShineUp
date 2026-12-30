"""Leaving a page: whatever is open in the editor, the next page comes whole and without dressing the window anew.
Run: python tests/test_page_change.py"""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import apart  # noqa: E402,F401  (first: keeps the user's own files out of it)
import app.core as core                                                    # noqa: E402

ROOT = Path(tempfile.mkdtemp())
os.chdir(ROOT)
core.PROJECTS_DIR, core.USER_DATA_DIR, core.SETTINGS_FILE = ROOT / "p", ROOT, ROOT / "s.json"
core.MEDIA_DIR = ROOT / "assets" / "media"
core.PROJECTS_DIR.mkdir()
core.SETTINGS_FILE.write_text(json.dumps({"language": "en", "theme_mode": "light", "animations_enabled": False}))

from PySide6.QtTest import QTest                                           # noqa: E402
from PySide6.QtWidgets import QApplication                                 # noqa: E402

app = QApplication([])
import app.widgets.name_dialog as name_dialog                              # noqa: E402
import app.widgets.notifications as notifications                          # noqa: E402
from app.window.main_window import StageOne                                # noqa: E402

notifications.store().save = lambda: None
name_dialog.ask_presentation_name = lambda *k, **m: "Pages"
window = StageOne()
window.recovery_dir = ROOT / "recovery"
window.resize(1400, 840)
window.show()
QTest.qWait(300)
window.start_blank_slide()
QTest.qWait(300)
window.slide_canvas.add_shape("rectangle")
assert window.save_design_project()
QTest.qWait(100)
faults, dressed = [], []


def note(kind, error, trace):
    faults.append(repr(error))
    sys.__excepthook__(kind, error, trace)


sys.excepthook = note
whole = window.apply_theme
window.apply_theme = lambda *k: (dressed.append(1), whole(*k))


def rows_apart():
    return window.home_continue.geometry().bottom() < window.home_start_row.y()


def home_and_back(what):
    window.open_workspace_home()
    QTest.qWait(80)
    assert window.pages.currentWidget() is window.home_page and not faults, (what, faults)
    assert not dressed, f"{what}: the whole window was dressed anew, which takes over a second"
    assert rows_apart(), f"{what}: the rows lie over each other"
    window.workspace_tabs.setCurrentIndex(1)
    QTest.qWait(80)
    assert window.pages.currentWidget() is window.create_page and not faults, (what, faults)


def test_leaving_the_editor_with_anything_open():
    home_and_back("the plain editor")
    for name in ("open_background_drawer", "open_photo_drawer", "toggle_icon_drawer", "show_canvas_layers", "open_all_text",
                 "open_effects_drawer", "choose_shape_animation"):
        window.show_design_page(0)
        window.slide_canvas.set_selection([0])
        getattr(window, name)()
        QTest.qWait(80)
        window.grab()
        home_and_back(name)


def test_after_writing_in_a_code_box():
    canvas = window.slide_canvas
    canvas.set_selection([])
    canvas.add_code()
    QTest.qWait(80)
    home_and_back("a code box")


def test_home_puts_its_rows_right_at_once():
    window.open_workspace_home()
    QTest.qWait(80)
    card = window.home_continue
    card.show_presentation("", "", [], 0)         # as before the first presentation: a low card
    window.home_rows.activate()
    low = card.height()
    window.refresh_recent_activity()
    at_once = window.home_start_row.y()
    window.home_rows.activate()
    assert card.height() > low and at_once == window.home_start_row.y(), "the rows stand wrong until the next layout"


def test_a_clipboard_held_by_another_program():
    from app.table_data import from_clipboard, looks_copied
    assert looks_copied(None) is False and from_clipboard(None) is None


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name, flush=True)
    os._exit(0)
