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

from PySide6.QtCore import QPointF, QRectF, Qt                                   # noqa: E402
from PySide6.QtGui import QColor, QImage                                   # noqa: E402
from PySide6.QtTest import QTest                                           # noqa: E402
from PySide6.QtWidgets import QApplication                                 # noqa: E402

app = QApplication([])
import app.widgets.name_dialog as name_dialog                              # noqa: E402
import app.widgets.notifications as notifications                          # noqa: E402
notifications.store().save = lambda: None
name_dialog.ask_presentation_name = lambda *k, **m: "Diagrams"
from app import diagrams as D                                              # noqa: E402
from app.themes import restyle_page, theme                                 # noqa: E402
from app.crop import picture_rect                                           # noqa: E402
from app.widgets import diagram_window                                     # noqa: E402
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
                assert kind == "centred" or not any(a.intersects(b) for n, a in enumerate(boxes) for b in boxes[:n]), (kind, size, text[:20], len(boxes))
                if D.count(kind, D.read_lines(text)) <= D.MOST[kind]:
                    assert D.lines_of(items) == D.read_lines(text), kind
    canvas.deleteLater()


def test_kinds_and_groups():
    assert len(D.KINDS) == len(set(D.KINDS)) == 41 and set(D.KINDS) == set(D.NAMES) == set(D.MOST) == set(D.LAYOUT) | D.WHOLE
    rows = [line.split("\t") for line in (Path(core.APP_DIR) / "assets/ui_languages.tsv").read_text(encoding="utf8").splitlines()]
    there = {row[0] for row in rows}
    assert {*D.NAMES.values(), *D.STYLES.values(), *(name for name, _ in D.GROUPS), "Remove image"} <= there


def test_styles():
    lines, look = D.read_lines(TEXT), theme("minimal")
    for kind in D.KINDS:
        plain = D.build(kind, lines, look, (60, 100, 800, 330))
        for style in D.STYLES:
            items = D.build(kind, lines, look, (60, 100, 800, 330), style=style)
            assert [(i["x"], i["y"], i.get("text")) for i in items] == [(i["x"], i["y"], i.get("text")) for i in plain], (kind, style)
            assert D.lines_of(items) == D.lines_of(plain)
    # A colour changed by hand stays when words change, and goes when another style is chosen.
    items = D.build("cards", lines, look, (0, 0, 800, 330), style="colours")
    items[0]["color"] = QColor("#123456")
    more = D.build("cards", [*lines, (0, "Four")], look, (0, 0, 800, 330), before=items, style="colours")
    assert more[0]["color"] == QColor("#123456") and more[2]["color"] == items[2]["color"]
    assert D.build("cards", lines, look, (0, 0, 800, 330), before=items, style="dark")[0]["color"] != QColor("#123456")
    # Another theme for the slide: the style is made again in its colours.
    page = {"items": D.build("cards", lines, look, (0, 0, 800, 330), style="colours"), "background": QColor("white"), "theme": "minimal"}
    restyle_page(page, "midnight")
    now = D.build("cards", lines, theme("midnight"), (0, 0, 800, 330), style="colours")
    assert [i["color"].name() for i in page["items"]] == [i["color"].name() for i in now]


def photo(name, w, h):
    image = QImage(w, h, QImage.Format.Format_RGB32)
    image.fill(QColor("#336699"))
    image.save(str(ROOT / name))
    return str(ROOT / name)


def test_pictures():
    wide, tall = photo("wide.png", 400, 100), photo("tall.png", 100, 400)
    lines = D.read_lines("One\nTwo\nThree")
    for kind in D.PICTURED:
        items = D.build(kind, lines, theme("minimal"), (60, 100, 800, 330), pictures={0: wide})
        empty = D.build(kind, lines, theme("minimal"), (60, 100, 800, 330))
        there = [i for i in items if i["type"] == "image"]
        assert len(there) == 1 and there[0]["path"] == wide and len(items) == len(empty)
        first = next(i for i in empty if D.empty_place(i))
        assert [there[0][k] for k in "xywh"] == [first[k] for k in "xywh"]
        shown = picture_rect(there[0])
        assert abs(shown.width() / shown.height() - 4) < .01, kind                 # never stretched
        # Opened again with one line more: the picture's own look stays.
        there[0]["opacity"] = 60
        again = D.build(kind, [*lines, (0, "Four")], theme("minimal"), (60, 100, 800, 330), before=items, pictures={0: there[0]})
        assert next(i for i in again if i["type"] == "image")["opacity"] == 60
    assert not any(i["type"] == "image" for i in D.build("piclist", lines, theme("minimal"), (0, 0, 800, 330), pictures={0: str(ROOT / "none.png")}))
    assert D.follow({0: "a", 2: "c"}, ["x", "y", "z"], ["new", "x", "y", "z"]) == {1: "a", 3: "c"}
    assert D.follow({1: "b"}, ["x", "y"], ["x", "why"]) == {1: "b"} and D.follow({1: "b"}, ["x", "y"], ["x"]) == {}
    assert D.follow({0: "a"}, ["x", "y"], ["y", "x"]) == {1: "a"}
    assert tall


def test_places_in_the_editor():
    window = StageOne(None)
    window.recovery_dir = ROOT / "r2"
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    window.show()
    QTest.qWait(200)
    window.start_blank_slide()
    canvas = window.slide_canvas
    canvas.items.clear()
    one, two = photo("a.png", 300, 200), photo("b.png", 200, 300)
    files, real = [[one]], diagram_window.ask_pictures
    diagram_window.ask_pictures = lambda parent: files.pop(0) if files else []

    def answer(self):
        self.show()
        self.field.setPlainText("Cat\nDog\nFox")
        self.tiles["picround"].click()
        assert self.stack.count() == 6 and len(self.tiles) == 41
        place = self.view.places[1]
        box = self.view.page_box()
        scale = box.width() / self.view.shape[0]
        spot = QPointF(box.x() + (place["x"] + place["w"] / 2) * scale, box.y() + (place["y"] + place["h"] / 2) * scale).toPoint()
        QTest.mouseClick(self.view, Qt.MouseButton.LeftButton, pos=spot)
        assert list(self.pictures) == [1]
        self.field.setPlainText("Ant\nCat\nDog\nFox")                             # the picture stays with its word
        self.changed()
        assert list(self.pictures) == [2]
        self.chips["colours"].click()
        self.take()
        return self.result()
    asked, DiagramWindow.exec = DiagramWindow.exec, answer
    DiagramWindow.setVisible = lambda self, on, was=DiagramWindow.setVisible: (self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen), was(self, on))
    assert window.add_canvas_diagram()
    images = [i for i in canvas.items if i["type"] == "image"]
    assert len(images) == 1 and images[0]["diagram"]["picture"] == 2 and images[0]["group"]
    # Two files for the first empty place fill the next empty one as well.
    files.append([one, two])
    before = len(canvas.undo_stack)
    canvas.placeRequested.emit(next(n for n, i in enumerate(canvas.items) if D.empty_place(i)))
    assert sorted(i["diagram"]["picture"] for i in canvas.items if i["type"] == "image") == [0, 1, 2] and len(canvas.undo_stack) == before + 1
    assert len({i["group"] for i in canvas.items}) == 1
    canvas.undo()
    assert sum(i["type"] == "image" for i in canvas.items) == 1
    # Opened again: the picture and the style are still there.
    canvas.set_selection(canvas.members(0))

    def look(self):
        assert list(self.pictures) == [2] and self.style_name == "colours" and self.tiles["picround"].isChecked()
        assert self.stack.currentIndex() == 5
        return 0
    DiagramWindow.exec = look
    assert not window.edit_canvas_diagram()
    DiagramWindow.exec, diagram_window.ask_pictures = asked, real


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
