"""Tables that follow their Excel file: new numbers by themselves, hand-written cells kept, other people's paths never read."""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication  # noqa: E402

import app.core as core  # noqa: E402

ROOM = Path(tempfile.mkdtemp())
core.PROJECTS_DIR = ROOM / "p"
core.PROJECTS_DIR.mkdir()
core.SETTINGS_FILE = ROOM / "s.json"
core.USER_DATA_DIR = ROOM
core.SETTINGS_FILE.write_text(json.dumps({"language": "tr", "theme_mode": "dark", "animations_enabled": False}))
application = QApplication.instance() or QApplication([])
import app.widgets.notifications as notes  # noqa: E402
from app.window import table_watch  # noqa: E402
from app.window.main_window import StageOne  # noqa: E402

notes.store().save = lambda: None
window = StageOne()
window.recovery_dir = ROOM / "r"
for _ in range(30):
    application.processEvents()
    time.sleep(.01)
window.pages.setCurrentWidget(window.create_page)
canvas = window.slide_canvas
window._table_timer.stop()


def write(name, words):
    path = ROOM / name
    path.write_text(words, encoding="utf-8")
    os.utime(path, ns=(time.time_ns(), time.time_ns()))
    return path


def rounds(count=4):
    window.pages.setCurrentWidget(window.create_page)
    for _ in range(count):
        window.look_at_table_files()
        end = time.time() + 5
        while window._table_looker.busy and time.time() < end:
            application.processEvents()
            time.sleep(.005)
        application.processEvents()


canvas.items.clear()
path = write("n.csv", "Ad;Not\nAyşe;90\nAli;70\n")
assert window.import_table_file(str(path))
rounds()
canvas.change_table(0, lambda t: t["cells"][2].__setitem__(1, "elle"))
steps = len(canvas.undo_stack)
write("n.csv", "Ad;Not\nAyşe;95\nAli;70\n")
rounds()
assert canvas.items[0]["cells"] == [["Ad", "Not"], ["Ayşe", "95"], ["Ali", "elle"]], canvas.items[0]["cells"]
assert len(canvas.undo_stack) == steps
write("n.csv", "Ad;Not\nAyşe;95\nAli;71\nVeli;60\n")
rounds()
assert canvas.items[0]["cells"][2:] == [["Ali", "71"], ["Veli", "60"]]

# On another slide, and off when the person says so.
window.design_pages.append(window.blank_design_page())
window.rebuild_slide_strip()
if True:
    window.switch_design_page(1)
    write("n.csv", "Ad;Not\nAyşe;1\nAli;71\nVeli;60\n")
    rounds()
    assert window.design_pages[0]["items"][0]["cells"][1] == ["Ayşe", "1"]
    window.switch_design_page(0)
canvas.set_selection([0])
window.refresh_table_panel()
assert window.table_follow.isChecked()
window.table_follow.click()
write("n.csv", "Ad;Not\nAyşe;2\nAli;71\nVeli;60\n")
rounds()
assert canvas.items[0]["cells"][1] == ["Ayşe", "1"] and not window.table_follow.isChecked()
window.table_follow.click()
rounds()
assert canvas.items[0]["cells"][1] == ["Ayşe", "2"]

# A long list over several slides follows too, and its last slide takes the new rows.
canvas.items.clear()
write("l.csv", "Ad;Not\n" + "".join(f"Kişi {n};{n}\n" for n in range(1, 21)))
from app.table_data import read_file  # noqa: E402
sheet = read_file(str(ROOM / "l.csv"))[0]
first = window.design_index
window.place_on_slides(sheet, {"path": str(ROOM / "l.csv"), "sheet": sheet.name, "area": [0, 0, 20, 1]}, True)
write("l.csv", "Ad;Not\n" + "".join(f"Kişi {n};{n * 10}\n" for n in range(1, 23)))
rounds()
window.capture_design_page()
tables = [i for p in window.design_pages for i in p["items"] if i.get("type") == "table" and "l.csv" in i["source"]["path"]]
assert [t["rows"] for t in tables] == [15, 9] and all(t["cells"][0] == ["Ad", "Not"] for t in tables), [t["rows"] for t in tables]
assert tables[1]["cells"][-1] == ["Kişi 22", "220"] and tables[0]["cells"][1] == ["Kişi 1", "10"]
assert all(t["y"] + t["h"] <= canvas.slide_h for t in tables)

# A place named by someone else's presentation is not opened.
seen = []
table_watch.read_file = lambda p: seen.append(p)
canvas.items[:] = [i for i in canvas.items if i.get("type") == "table"][:1]
canvas.items[0]["source"] = {**canvas.items[0]["source"], "path": r"\\elsewhere\share\x.xlsx"}
window.design_pages[:] = [window.design_pages[window.design_index]]
window.design_index = 0
rounds(2)
assert not any("elsewhere" in p for p in seen) and not window.table_follows(canvas.items[0])
print("ok")
sys.stdout.flush()
os._exit(0)
