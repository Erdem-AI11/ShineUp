"""Ready-made diagrams: the list, every kind's layout, and adding, changing, saving and exporting one in the editor."""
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
core.SETTINGS_FILE.write_text(json.dumps({"language": "en", "theme_mode": "light", "animations_enabled": False}))

from PySide6.QtCore import QRectF, Qt                                      # noqa: E402
from PySide6.QtGui import QColor                                           # noqa: E402
from PySide6.QtTest import QTest                                           # noqa: E402
from PySide6.QtWidgets import QApplication                                 # noqa: E402

app = QApplication([])
import app.widgets.name_dialog as name_dialog                              # noqa: E402
import app.widgets.notifications as notifications                          # noqa: E402
notifications.store().save = lambda: None
name_dialog.ask_presentation_name = lambda *k, **m: "Diagrams"
from app import diagrams as D                                              # noqa: E402
from app.themes import theme                                               # noqa: E402
from app.widgets.canvas import SlideCanvas                                 # noqa: E402
from app.widgets.diagram_window import DiagramWindow                       # noqa: E402
from app.window.main_window import StageOne                                # noqa: E402

TEXT = "One\n\tfirst\n\tsecond\nTwo\nThree\n\tthird"


def test_list():
    assert D.read_lines("• One\n\n  - under\n\t\t\tdeep\nTwo") == [(0, "One"), (1, "under"), (2, "deep"), (0, "Two")]
    assert D.read_lines("\t\tFirst") == [(0, "First")] and D.read_lines(" \n") == []
    assert D.write_lines(D.read_lines(TEXT)) == TEXT


def test_every_kind_stays_in_its_box():
    canvas = SlideCanvas()
    long = "\n".join(f"Responsibility {n}\n\tan explanation of some length" for n in range(30))
    for size in ((800, 330), (380, 640), (300, 120)):
        box = (60, 100, *size)
        frame = QRectF(*box).adjusted(-3, -3, 3, 3)
        for kind in D.KINDS:
            for text in ["One", "One\nTwo", TEXT, long] + ["\n".join("abcdefghijkl"[:n]) for n in range(3, 13)]:
                items = D.build(kind, D.read_lines(text), theme("minimal"), box, canvas)
                assert items, kind
                for item in items:
                    assert item["w"] > 0 and item["h"] > 0, (kind, size, text)
                    if not item.get("rotation"):
                        assert frame.contains(QRectF(item["x"], item["y"], item["w"], item["h"])), (kind, size, text[:20], item)
                boxes = [QRectF(i["x"], i["y"], i["w"], i["h"]).adjusted(1, 1, -1, -1) for i in items
                         if i["diagram"]["line"] >= 0 and i.get("shape") == "rectangle"]
                assert not any(a.intersects(b) for n, a in enumerate(boxes) for b in boxes[:n]), (kind, size, text[:20], len(boxes))
                if D.count(kind, D.read_lines(text)) <= D.MOST[kind]:
                    assert D.lines_of(items) == D.read_lines(text), kind
    canvas.deleteLater()


def test_editor():
    window = StageOne(None)
    window.recovery_dir = ROOT / "r"
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    window.show()
    QTest.qWait(300)
    window.start_blank_slide()
    QTest.qWait(200)
    canvas = window.slide_canvas
    canvas.items.clear()
    typed = {}

    def answer(self):
        if "text" in typed:
            self.field.setPlainText(typed["text"])
        if "kind" in typed:
            self.tiles[typed["kind"]].click()
        typed["seen"] = self.field.toPlainText()
        if typed.get("cancel"):
            return 0
        self.take()
        return self.result()
    DiagramWindow.exec = answer

    typed["text"] = ""
    assert not window.add_canvas_diagram() and not canvas.items             # nothing written: nothing added
    typed["text"] = TEXT
    assert window.add_canvas_diagram()
    assert len({i["group"] for i in canvas.items}) == 1 and not window.diagram_button.isHidden()

    # Words changed on the slide and a colour chosen by hand are still there when it is opened again.
    two = next(i for i in canvas.items if i["text"] == "Two")
    two["text"], two["color"] = "Zwei", QColor("#123456")
    group, box = two["group"], D.room(canvas.items)
    typed.pop("text")
    typed["cancel"] = True
    before = len(canvas.undo_stack)
    assert not window.edit_canvas_diagram() and len(canvas.undo_stack) == before
    assert typed["seen"] == TEXT.replace("Two", "Zwei")
    typed.update(cancel=False, text=typed["seen"] + "\nFour")
    assert window.edit_canvas_diagram() and len(canvas.undo_stack) == before + 1
    assert QColor(next(i for i in canvas.items if i["text"] == "Zwei")["color"]) == QColor("#123456")
    assert {i["group"] for i in canvas.items} == {group} and len(D.lines_of(canvas.items)) == 7
    assert all(abs(a - b) < 3 for a, b in zip(box, D.room(canvas.items)))
    canvas.undo()
    assert len(D.lines_of(canvas.items)) == 6

    # Another kind with the same list; other objects keep their place in the pile.
    canvas.add_shape("star")
    canvas.set_selection(canvas.members(0))
    canvas.selection_group = canvas.members(0)
    typed.update(kind="pyramid")
    typed.pop("text")
    assert window.edit_canvas_diagram() and canvas.items[-1]["shape"] == "star"
    assert canvas.items[0]["diagram"]["kind"] == "pyramid"
    canvas.selection_group = []
    canvas.set_selection([len(canvas.items) - 1])
    assert window.diagram_button.isHidden() and not window.edit_canvas_diagram()

    # A list in a text box is taken over.
    canvas.add_text("• Tea\n• Coffee", 10, 10, 200, 80, 20)
    typed.update(kind="cycle", cancel=True)
    window.add_canvas_diagram()
    assert typed["seen"] == "Tea\nCoffee"

    # Saved and opened again, and in PowerPoint as real shapes.
    page = {**window.design_pages[0], "items": canvas.items, "background": canvas.background}
    from pptx import Presentation
    import shine_export
    pictures = shine_export.write_presentation(ROOT / "d.pptx", [page], lambda *k: None, lambda item: (item["font"], "#FFFFFF"))
    words = [s.text_frame.text for top in Presentation(ROOT / "d.pptx").slides[0].shapes for s in getattr(top, "shapes", [top]) if s.has_text_frame]
    assert not pictures and "One" in words[words.index(next(w for w in words if w.startswith("One")))], (pictures, words)
    assert window.save_design_project()
    saved = json.loads((window.active_project_path / "project.json").read_text(encoding="utf8"))
    assert '"diagram"' in json.dumps(saved) or any('"diagram"' in f.read_text(encoding="utf8") for f in window.active_project_path.rglob("*.json"))


for name, test in list(globals().items()):
    if name.startswith("test_"):
        test()
        print("ok", name, flush=True)
os._exit(0)
