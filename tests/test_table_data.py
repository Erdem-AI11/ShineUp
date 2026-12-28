"""Tables from Excel: cells it copies, .xlsx and .csv files, and their way onto the slide, into a table and a chart."""
import json
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QLocale, QMimeData, QPoint, Qt, QTimer  # noqa: E402

from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QLabel, QMessageBox, QPushButton, QTableWidget, QTableWidgetSelectionRange  # noqa: E402

QLocale.setDefault(QLocale(QLocale.Language.Turkish, QLocale.Country.Turkey))
QLocale.system = staticmethod(lambda: QLocale(QLocale.Language.Turkish, QLocale.Country.Turkey))
import app.core as core  # noqa: E402

ROOM = Path(tempfile.mkdtemp())
core.PROJECTS_DIR = ROOM / "p"
core.PROJECTS_DIR.mkdir()
core.SETTINGS_FILE = ROOM / "s.json"
core.USER_DATA_DIR = ROOM
core.SETTINGS_FILE.write_text(json.dumps({"language": "tr", "theme_mode": "dark", "animations_enabled": False}))
application = QApplication.instance() or QApplication([])
import app.widgets.notifications as notes  # noqa: E402
from app.table_data import NotATable, from_clipboard, from_text, general, read_file, shown  # noqa: E402
from app.table_items import MAX_COLS, MAX_ROWS, cell_align, new_table, normalize, remove_col  # noqa: E402
from app.window.editor_charts import parse_cell  # noqa: E402
from app.window.main_window import StageOne  # noqa: E402

notes.store().save = lambda: None
COPIED = (Path(__file__).parent / "excel_copy.html").read_text(encoding="utf-8")       # put there by the real Excel


def mime(words=None, page=None):
    made = QMimeData()
    if words is not None:
        made.setText(words)
    if page is not None:
        made.setHtml(page)
    return made


def workbook(path):
    from xlsxwriter import Workbook
    book = Workbook(str(path))
    sheet, kind = book.add_worksheet("Satışlar"), book.add_format
    for c, word in enumerate(["Ürün", "Tarih", "Fiyat"]):
        sheet.write(2, c + 1, word, kind({"bg_color": "#4472C4", "font_color": "#FFFFFF"}))
    sheet.write(3, 1, "Kalem")
    sheet.write_datetime(3, 2, datetime(2025, 1, 1), kind({"num_format": "dd.mm.yyyy"}))
    sheet.write(3, 3, 1234.5, kind({"num_format": '#,##0.00 "TL"'}))
    sheet.write(4, 1, "gizli")
    sheet.set_row(4, None, None, {"hidden": 1})
    sheet.merge_range(5, 1, 5, 2, "Toplam")
    sheet.write_formula(5, 3, "=SUM(D4:D5)", None, 1234.5)
    big = book.add_worksheet("Büyük")
    for r in range(60):
        for c in range(20):
            big.write(r, c, r * c)
    book.add_worksheet("Boş")
    secret = book.add_worksheet("Gizli")
    secret.write(0, 0, "x")
    secret.hide()
    book.close()


# ----- numbers as Excel shows them
for value, code, want in ((1200, "#,##0", "1.200"), (-7, "#,##0", "-7"), (.125, "0.0%", "12,5%"), (1234.5, '#,##0.00 "TL"', "1.234,50 TL"),
                          (-1234.5, "#,##0.00_);[Red](#,##0.00)", "(1.234,50)"), (0, '0;-0;"yok"', "yok"), (1234567, '0.0,,"M"', "1,2M"),
                          (45658, "dd.mm.yyyy", "01.01.2025"), (.5625, "h:mm", "13:30"), (45721, "d mmmm yyyy", "5 Mart 2025"),
                          (1.5, "[h]:mm", "36:00"), (.0423, "mm:ss", "00:55"), (5, "000", "005"), (2.5, "0.##", "2,5"), (2, "General", "2")):
    assert shown(value, code) == want, (value, code, shown(value, code), want)
assert [general(n) for n in (.1 + .2, 1 / 3, 12345678901, 1.5e20, -4.0)] == ["0,3", "0,333333333", "12345678901", "1,5E+20", "-4"]

# ----- cells copied in Excel
sheet = from_clipboard(mime("x", COPIED))
assert (sheet.rows, sheet.cols) == (7, 6), (sheet.rows, sheet.cols)
assert sheet.cells[0][0] == "Ürün şığ" and sheet.cells[1] == ["Kalem", "01.01.2025", "1.200", "12,50 TL", "12,5%", "iki\nsatır"]
assert sheet.fills[0, 0] == "#4472c4" and sheet.inks[0, 0] == "#ffffff" and sheet.fills[2, 2] == "#ffc000"
assert sheet.merges == [[4, 0, 1, 3]]
assert from_clipboard(mime("düz yazı")) is None and from_clipboard(mime("a", "<p>a</p>")) is None
assert from_clipboard(mime("def f():\n\treturn 1\n\t\tx")) is None and from_clipboard(mime("\tif x:\n\ty")) is None, "code is not a table"
assert from_clipboard(mime('a\t"iki\nsatır"\r\n1\t2\r\n')).cells == [["a", "iki\nsatır"], ["1", "2"]]
assert from_text("\t\t\n\t\t") is None

narrow = from_clipboard(mime("Ad\tTutar\nAli\t123.456,50 TL\n", "<html><meta content=Excel.Sheet><table><tr><td>Ad<td>Tutar<tr><td>Ali<td align=center>####</table>"))
assert narrow.cells[1] == ["Ali", "123.456,50 TL"] and narrow.sides[1, 1] == "right"

# ----- files
workbook(ROOM / "a.xlsx")
one, two = read_file(ROOM / "a.xlsx")
assert one.name == "Satışlar" and one.cells == [["Ürün", "Tarih", "Fiyat"], ["Kalem", "01.01.2025", "1.234,50 TL"], ["Toplam", "", "1234,5"]], one.cells
assert one.merges == [[2, 0, 1, 2]] and one.fills[0, 0] == "#4472c4" and (two.rows, two.cols) == (60, 20)
for words, code in (("Ad;Not\nAyşe;90,5\n", "utf-8"), ("Ad,Not\nAyşe,\"90,5\"\n", "utf-8-sig"), ("Ad;Not\nAyşe;90,5\n", "cp1254"), ("Ad\tNot\nAyşe\t90,5\n", "utf-16")):
    (ROOM / "b.csv").write_bytes(words.encode(code))
    assert read_file(ROOM / "b.csv")[0].cells == [["Ad", "Not"], ["Ayşe", "90,5"]], (words, code)
(ROOM / "bad.xlsx").write_bytes(b"not a zip")
(ROOM / "half.xlsx").write_bytes((ROOM / "a.xlsx").read_bytes()[:3000])
for name in ("bad.xlsx", "half.xlsx", "missing.xlsx"):
    try:
        read_file(ROOM / name)
        raise AssertionError(name)
    except NotATable:
        pass
(ROOM / "empty.csv").write_text("")
assert read_file(ROOM / "empty.csv") == []

for words, want in (("1.234,50 TL", 1234.5), ("₺12", 12), ("(5)", -5), ("%12,5", 12.5), ("1.200", 1200), ("0,3", .3), ("-7", -7), ("yok", None), ("1,234.5", 1234.5)):
    assert parse_cell(words) == want, (words, parse_cell(words))

# Excel's old format, saved by the real Excel from the same table as the copied cells.
old = read_file(Path(__file__).parent / "excel_old.xls")
assert [(s.name, s.rows, s.cols) for s in old] == [("Satışlar", 7, 6), ("Büyük", 80, 20)]
assert old[0].cells == sheet.cells and old[0].merges == sheet.merges and old[0].fills == sheet.fills
assert old[0].inks[4, 0] == "#c00000" and {**old[0].sides, (4, 1): 0, (4, 2): 0} == {**sheet.sides, (4, 1): 0, (4, 2): 0}
raw = (Path(__file__).parent / "excel_old.xls").read_bytes()
for n in range(0, len(raw), 997):                      # broken files say so, whatever is broken in them
    (ROOM / "c.xls").write_bytes(raw[:n] if n % 2 else raw[:n] + bytes(64) + raw[n + 64:])
    try:
        read_file(ROOM / "c.xls")
    except NotATable:
        pass
(ROOM / "web.xls").write_text("<html><table><tr><td>a<td>b<tr><td>1<td>2</table>", encoding="utf-8")
assert read_file(ROOM / "web.xls")[0].cells == [["a", "b"], ["1", "2"]]
(ROOM / "lock.xlsx").write_bytes(raw)
try:
    read_file(ROOM / "lock.xlsx")
    raise AssertionError
except NotATable as problem:
    assert str(problem) == "locked"

# ----- in the editor
window = StageOne(None)
window.recovery_dir = ROOM
window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
window.resize(1360, 820)
window.show()
window.start_blank_slide()
window.close_look_drawers()
canvas = window.slide_canvas
canvas.items.clear()
QTest.qWait(200)
board = QApplication.clipboard()
said = []
QMessageBox.information = staticmethod(lambda *words: said.append(words[-1]))

board.setMimeData(mime("x", COPIED))
assert canvas.can_paste()
canvas.paste_clipboard()
item = canvas.items[-1]
assert item["type"] == "table" and (item["rows"], item["cols"]) == (7, 6) and item["header"]
assert 0 <= item["x"] and item["x"] + item["w"] <= canvas.slide_w and 0 <= item["y"] and item["y"] + item["h"] <= canvas.slide_h
canvas.undo()
assert not canvas.items

# What is copied in Shine Up afterwards comes first, and Excel's again when that is newer.
board.setMimeData(mime("a\tb\n1\t2"))
canvas.paste_clipboard()
canvas.copy_selected()
canvas.paste_clipboard()
assert len(canvas.items) == 2 and canvas.items[1]["cells"] == [["a", "b"], ["1", "2"]]
board.setMimeData(mime("c\td\n3\t4"))
canvas.paste_clipboard()
assert canvas.items[-1]["cells"][0] == ["c", "d"]
board.setMimeData(mime("düz yazı"))
canvas.paste_clipboard()
assert len(canvas.items) == 4, "plain words leave the copied object in place"

# Into a chosen cell, also while typing in it; the table grows.
canvas.set_selection([2])
canvas.table_cell = (canvas.items[2], 1, 1)
board.setMimeData(mime("x\ty\nz\tw"))
canvas.paste_clipboard()
assert canvas.items[2]["cells"] == [["c", "d", ""], ["3", "x", "y"], ["", "z", "w"]], canvas.items[2]["cells"]
canvas.start_table_edit(2, 0, 0)
canvas.table_editor.paste()
assert canvas.items[2]["cells"][:2] == [["x", "y", ""], ["z", "w", "y"]] and canvas.table_editing is None
canvas.start_table_edit(2, 0, 2)
board.setMimeData(mime("tek"))
canvas.table_editor.paste()
canvas.finish_table_edit()
assert canvas.items[2]["cells"][0][2] == "tek"

# A file: straight on when it is small, a choice of sheet and cells otherwise.
canvas.items.clear()
canvas.set_selection([])
(ROOM / "b.csv").write_text("Ad;Not\nAyşe;90,5\n", encoding="utf-8")
window.import_dropped_media([str(ROOM / "b.csv")], QPoint(5, 5))
assert canvas.items[-1]["cells"] == [["Ad", "Not"], ["Ayşe", "90,5"]] and canvas.items[-1]["x"] == 0


def pick():
    dialog = window._table_dialog
    dialog.findChild(QComboBox, "tableSheets").setCurrentIndex(1)
    cells, add = dialog.findChild(QTableWidget, "tableCells"), dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok)
    assert add.isEnabled() and len(cells.selectedIndexes()) == MAX_ROWS * MAX_COLS
    cells.selectAll()
    assert not add.isEnabled()
    cells.clearSelection()
    assert not add.isEnabled()
    cells.setCurrentCell(2, 3)
    cells.setRangeSelected(QTableWidgetSelectionRange(2, 3, 5, 6), True)
    assert add.isEnabled()
    add.click()


QTimer.singleShot(200, pick)
assert window.import_table_file(str(ROOM / "a.xlsx"))
assert canvas.items[-1]["cells"][0] == ["6", "8", "10", "12"] and canvas.items[-1]["rows"] == 4
QTimer.singleShot(200, lambda: window._table_dialog.reject())
count = len(canvas.items)
assert not window.import_table_file(str(ROOM / "a.xlsx")) and len(canvas.items) == count
for name in ("bad.xlsx", "empty.csv", "eski.ods"):
    assert not window.import_table_file(str(ROOM / name))
assert len(said) == 3 and len(set(said)) == 3, said

# Sides: numbers on the right with the name over them, changed for the chosen cells, kept by a taken column.
canvas.items.clear()
canvas.set_selection([])
board.setMimeData(mime("x", COPIED))
canvas.paste_clipboard()
item = canvas.items[0]
assert [cell_align(item, *spot) for spot in ((0, 0), (0, 3), (1, 0), (1, 2), (4, 0), (4, 4), (0, 5))] == ["left", "right", "left", "right", "center", "center", "left"]
window.table_sides["center"].click()
item = canvas.items[0]
assert all(cell_align(item, r, c) == "center" for r in range(7) for c in range(6)) and window.table_sides["center"].isChecked()
canvas.table_cell, canvas.table_cell_end = (item, 1, 1), None
window.table_align("left")
assert cell_align(canvas.items[0], 1, 1) == "left" and cell_align(canvas.items[0], 1, 2) == "center"
fresh = normalize(new_table(2, 3, 0, 0, 90, 40))
fresh["cell_aligns"] = {"1,2": "right"}
remove_col(fresh, 0)
assert fresh["cell_aligns"] == {"1,1": "right"}

# From the file again: today's numbers, more rows, the table's own look.
canvas.items.clear()
canvas.set_selection([])
(ROOM / "n.csv").write_text("Ad;Not\nAyşe;90\n", encoding="utf-8")
window.import_table_file(str(ROOM / "n.csv"))
canvas.change_table(0, lambda t: t["cell_fills"].update({"1,0": "#ffeeaa"}))
(ROOM / "n.csv").write_text("Ad;Not\nAyşe;95\nAli;70\n", encoding="utf-8")
assert not window.table_renew.isHidden()
window.table_renew.click()
assert canvas.items[0]["cells"] == [["Ad", "Not"], ["Ayşe", "95"], ["Ali", "70"]] and canvas.items[0]["cell_fills"] == {"1,0": "#ffeeaa"}
assert cell_align(canvas.items[0], 2, 1) == "right"
canvas.undo()
assert canvas.items[0]["cells"][1:] == [["Ayşe", "90"]]
window.add_canvas_table(2, 2)
window.refresh_table_panel()
assert window.table_renew.isHidden()

# A long list over several slides, with its names on each.
canvas.items.clear()
canvas.set_selection([])
(ROOM / "l.csv").write_text("Ad;Not\n" + "".join(f"Kişi {n};{n}\n" for n in range(1, 61)), encoding="utf-8")


def share():
    dialog = window._table_dialog
    dialog.findChild(QCheckBox, "tableSplit").setChecked(True)
    dialog.findChild(QTableWidget, "tableCells").selectAll()
    assert "5" in dialog.findChild(QLabel, "tableChosen").text()
    dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok).click()


pages = len(window.design_pages)
QTimer.singleShot(200, share)
assert window.import_table_file(str(ROOM / "l.csv")) and len(window.design_pages) == pages + 4
window.capture_design_page()
tables = [page["items"][0] for page in window.design_pages[window.design_index:window.design_index + 5]]
assert [t["rows"] for t in tables] == [15, 15, 15, 15, 5] and all(t["cells"][0] == ["Ad", "Not"] for t in tables)
assert tables[4]["cells"][-1] == ["Kişi 60", "60"] and len({(t["x"], t["y"], t["w"], t["font"]) for t in tables}) == 1

# Into the chart's data, names and numbers together.
canvas.items.clear()
canvas.set_selection([])
window.add_canvas_chart("column")
board.setMimeData(mime("Ay\tGelir\tGider\nOcak\t1.200,50 TL\t30\nŞubat\t900\t-5"))


def chart():
    dialog = next(x for x in QApplication.topLevelWidgets() if isinstance(x, QDialog) and x.isVisible())
    dialog.findChild(QPushButton, "chartPaste").click()
    dialog.accept()


QTimer.singleShot(300, chart)
window.edit_selected_chart()
made = canvas.items[-1]
assert made["labels"] == ["Ocak", "Şubat"], made["labels"]
assert [(s["name"], s["values"]) for s in made["series"]] == [("Gelir", [1200.5, 900]), ("Gider", [30, -5])], made["series"]

print("table data ok")
sys.stdout.flush()
os._exit(0)
