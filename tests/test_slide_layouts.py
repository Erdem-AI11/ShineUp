"""The presentation's own layouts on the slide master: made, filled, followed, changed, saved and taken away."""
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

from PySide6.QtGui import QColor                                           # noqa: E402
from PySide6.QtWidgets import QApplication                                 # noqa: E402

app = QApplication([])
import app.widgets.name_dialog as name_dialog                              # noqa: E402
import app.widgets.notifications as notifications                          # noqa: E402
notifications.store().save = lambda: None
name_dialog.ask_presentation_name = lambda *k, **m: "Layouts"
from app.window.main_window import StageOne                                # noqa: E402
from app.slide_master import deck_master, follow_slots, layouts_of, use_layout  # noqa: E402
from app.window import slide_layouts as L                                  # noqa: E402


def own(page):
    return [item for item in page["items"] if not item.get("from_master")]


def shared(page):
    return [item for item in page["items"] if item.get("from_master")]


window = StageOne(None)
window.recovery_dir = ROOT / "r"
window.start_blank_slide()


def test_a_layout_is_made_on_the_master():
    w = window
    w.insert_design_page()
    w.open_slide_master()
    assert w.master_layout_open is None and all(button.isHidden() for button in w.master_slots)
    w.add_master_field("number")
    w.capture_slide_master()
    w.show_master_part(L.new_layout(w)["id"])
    assert not any(button.isHidden() for button in w.master_slots) and w.master_picker.text() == "Layout 1"
    assert [item["text"] for item in w.slide_canvas.items] == ["2"] and not w.master_field_items("number")
    L.add_slot(w, "title")
    L.add_slot(w, "text")
    w.slide_canvas.items.append({**w.slide_canvas.text_item("Fixed", 10, 500, 100, 30, 14)})
    w.switch_master_part(None)
    assert [item["text"] for item in w.slide_canvas.items] == ["{slide}"]
    w.close_slide_master()
    master = deck_master(w.design_pages)
    assert len(master["items"]) == 1 and [item["text"] for item in layouts_of(master)[0]["items"]] == ["Title", "Text", "Fixed"]
    assert json.dumps(master)
    assert all(len(shared(page)) == 1 for page in w.design_pages)          # nobody uses the layout yet


def test_a_slide_fills_it_and_follows_it():
    w = window
    layout = layouts_of(deck_master(w.design_pages))[0]
    menu = w.layout_menu(w)
    menu.aboutToShow.emit()
    menu.aboutToShow.emit()
    assert [action.text() for action in menu.actions()].count("Layout 1") == 1
    L.insert_from_layout(w, layout["id"])
    page = w.design_pages[w.design_index]
    assert [item["text"] for item in own(page)] == ["Title", "Text"] and [item["text"] for item in shared(page)] == ["3", "Fixed"]
    own(page)[0]["text"] = "Mine"
    own(page)[1]["x"] = 5                                                   # moved by hand on this slide
    layout["items"][0].update(x=200, font=60, color="#ff112233")
    layout["items"][1].update(x=300, y=222)
    assert follow_slots(own(page), layout)
    title, text = own(page)
    assert (title["text"], title["x"], title["font"], title["color"].name()) == ("Mine", 200, 60, "#112233")
    assert (text["x"], text["y"]) == (5, 222) and not follow_slots(own(page), layout)


def test_words_move_into_the_fields():
    pages = window.design_pages
    c = window.slide_canvas
    pages[0]["items"] = [c.text_item("small", 700, 400, 100, 40, 12), c.text_item("BIG", 1, 1, 100, 40, 50), c.text_item("more", 2, 2, 100, 40, 12)]
    layout = layouts_of(deck_master(pages))[0]
    use_layout(pages, 0, layout["id"])
    texts = {item["text"]: item for item in own(pages[0])}
    assert set(texts) == {"small", "BIG", "more"} and texts["BIG"]["x"] == 200 and texts["small"]["y"] == 222 and texts["more"]["x"] == 2
    use_layout(pages, 0, None)
    assert {item["text"] for item in own(pages[0])} == {"small", "BIG", "more"} and [i["text"] for i in shared(pages[0])] == ["1"]


def test_a_slide_becomes_a_layout_with_its_ground():
    w = window
    w.show_design_page(0)
    c = w.slide_canvas
    c.background = QColor("#123456")
    c.items.append({"type": "shape", "shape": "rectangle", "x": 0, "y": 0, "w": 90, "h": 540, "color": QColor("#ff0000"), "opacity": 100,
                    "thickness": 0, "text": "", "font": 20, "font_family": "Segoe UI", "font_weight": 400, "bold": False, "dash": "Solid"})
    layout = L.layout_of_slide(w, 0)
    page = w.design_pages[0]
    assert layout["background"] == "#123456" and len(own(page)) == 3 and any(i.get("type") == "shape" for i in shared(page))
    L.put_layout(w, 1, layout["id"])
    assert w.design_pages[1]["background"].name() == "#123456" and len(own(w.design_pages[1])) == 3
    w.open_slide_master(next(i["master_ref"] for i in layout["items"] if i["type"] == "shape"))
    assert w.master_layout_open == layout["id"] and w.slide_canvas.items[w.slide_canvas.selected]["type"] == "shape"
    w.slide_canvas.background = QColor("#654321")
    w.close_slide_master()
    assert [page["background"].name() for page in w.design_pages[:2]] == ["#654321"] * 2
    assert w.design_pages[2]["background"].name() != "#654321"


def test_saved_and_taken_away():
    from PySide6.QtWidgets import QMessageBox
    w = window
    w.capture_design_page()
    kept = [w.portable_page(page) if hasattr(w, "portable_page") else page for page in w.design_pages]
    assert [page.get("master_layout") for page in kept][0]
    layout = next(one for one in layouts_of(deck_master(w.design_pages)) if one["id"] == w.design_pages[0]["master_layout"])
    ask, QMessageBox.question = QMessageBox.question, staticmethod(lambda *k, **m: QMessageBox.StandardButton.No)
    try:
        assert not L.remove_layout(w, layout["id"])
        QMessageBox.question = staticmethod(lambda *k, **m: QMessageBox.StandardButton.Yes)
        assert L.remove_layout(w, layout["id"])
    finally:
        QMessageBox.question = ask
    w.show_design_page(0)
    w.rebuild_slide_strip()
    assert not any(i.get("type") == "shape" for i in w.design_pages[0]["items"]) and len(own(w.design_pages[0])) == 3


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name, flush=True)
    os._exit(0)
