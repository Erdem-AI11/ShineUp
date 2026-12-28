"""Bullets and numbers in table cells: the letters of the lines, typing, the buttons, PowerPoint there and back."""
import faulthandler
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "windows")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app.core as core                                                    # noqa: E402

ROOT = Path(tempfile.mkdtemp())
core.PROJECTS_DIR, core.USER_DATA_DIR, core.SETTINGS_FILE = ROOT / "p", ROOT, ROOT / "s.json"
core.MEDIA_DIR = ROOT / "assets" / "media"
core.PROJECTS_DIR.mkdir()
core.SETTINGS_FILE.write_text(json.dumps({"language": "en", "theme_mode": "light", "animations_enabled": False, "confirm_close_tab": False}))

from PySide6.QtCore import Qt                                      # noqa: E402
from PySide6.QtTest import QTest                                           # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox                                 # noqa: E402

app = QApplication([])
faulthandler.dump_traceback_later(60, exit=True)
import app.widgets.name_dialog as name_dialog                              # noqa: E402
import app.widgets.notifications as notifications                          # noqa: E402
notifications.store().save = lambda: None
name_dialog.ask_presentation_name = lambda *k, **m: "Lists"
from app import table_items as T                                           # noqa: E402
from app.window.main_window import StageOne                                # noqa: E402


def test_lines():
    assert T.line_kinds("a\nb\nc", "-b") == "-bb" and T.line_kinds("a", "nnn") == "n"
    assert T.list_marks("a\n\nb\nc\nd", "nnn-n") == ["1.", "", "2.", "", "1."]
    assert T.carry_kinds("a\nb\nc", "a\nx\nb\nc", "-bb") == "--bb"
    assert T.carry_kinds("t\na\nb", "t\na\nb\nc", "-bb") == "-bbb"
    assert T.carry_kinds("t\na\nb", "a\nb", "-bb") == "bb"
    table = T.new_table(3, 3, 0, 0, 300, 200)
    table["cells"][1][1] = "one long line that wraps\ntwo"
    plain = T.text_height(table, 1, table["cells"][1][1], 100)
    T.set_cell_list(table, 1, 1, "bb")
    layout, _ = T.text_layout(table, 1, table["cells"][1][1], 100, "left", "bb")
    assert len(layout.marks) == 2 and layout.marks[0][0] == 0 and layout.lineAt(1).x() > 5
    assert T.text_height(table, 1, table["cells"][1][1], 100, "bb") >= plain
    T.add_row(table, 0)
    assert T.cell_list(table, 1, 1) == "" and T.cell_list(table, 2, 1) == "bb"
    table["cells"][2][2] = "x"
    T.merge_cells(table, 2, 1, 2, 2)
    assert T.cell_list(table, 2, 1) == "bb-"
    T.remove_row(table, 2)
    assert not table["cell_lists"]


def test_editor():
    window = StageOne(None)
    window.recovery_dir = ROOT / "r"
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    window.show()
    QTest.qWait(300)
    window.start_blank_slide()
    canvas = window.slide_canvas
    window.add_canvas_table(3, 3)
    canvas.start_table_edit(0, 1, 1)
    editor = canvas.table_editor
    editor.setPlainText("Head\none\ntwo")
    cursor = editor.textCursor()
    cursor.setPosition(5)
    cursor.movePosition(cursor.MoveOperation.End, cursor.MoveMode.KeepAnchor)
    editor.setTextCursor(cursor)
    canvas.finish_table_edit()
    window.table_lists["b"].click()                         # only the marked lines
    assert T.cell_list(canvas.items[0], 1, 1) == "-bb"
    canvas.start_table_edit(0, 1, 1)
    assert editor.kinds == "-bb" and not editor.marks.isHidden()
    QTest.keyClick(editor, Qt.Key.Key_Return)
    QTest.keyClicks(editor, "three")
    QTest.keyClick(editor, Qt.Key.Key_Return)
    assert editor.kinds == "-bbbb"
    QTest.keyClick(editor, Qt.Key.Key_Return)               # an empty item: the list ends
    assert editor.kinds == "-bbb-" and editor.toPlainText().count("\n") == 4
    QTest.keyClicks(editor, "end")
    canvas.finish_table_edit()
    assert T.cell_list(canvas.items[0], 1, 1) == "-bbb-"
    window.table_lists["n"].click()                         # nothing marked: the whole cell
    assert T.cell_list(canvas.items[0], 1, 1) == "nnnnn" and window.table_lists["n"].isChecked()
    window.table_lists["n"].click()
    assert not canvas.items[0]["cell_lists"]
    canvas.undo()
    canvas.undo()
    assert T.cell_list(canvas.items[0], 1, 1) == "-bbb-"

    import shine_export, shine_import, inspect
    out = ROOT / "t.pptx"
    window.capture_design_page()
    from pptx import Presentation
    from pptx.util import Emu
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    item = canvas.items[0]
    shape = shine_export._add_table(slide, item, item["x"], item["y"], item["w"], item["h"])
    deck.save(out)
    cell = Presentation(out).slides[0].shapes[0].table.cell(1, 1)
    found = shine_import._cell_lists([[Presentation(out).slides[0].shapes[0].table.cell(r, c) for c in range(3)] for r in range(3)], set())
    assert found == {"1,1": "-bbb-"}, found


for name, test in list(globals().items()):
    if name.startswith("test_"):
        test()
        print("ok", name, flush=True)
os._exit(0)
