"""The tools behind "⋯": what they do to the slides, without opening their windows.
Run: python tests/test_deck_tools.py, or pytest."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QPointF  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

from app import core  # noqa: E402
from app.widgets.canvas import SlideCanvas  # noqa: E402
from app.widgets.tool_parts import SlideStage, Stepper  # noqa: E402
from app.window.deck_tools import ISSUES, DeckToolsMixin  # noqa: E402
from app.window.editor_deck import EditorDeckMixin  # noqa: E402


class Deck(EditorDeckMixin, DeckToolsMixin):
    """The slides and the drawing of the editor, without its window."""
    show_design_page = rebuild_slide_strip = save_recovery_copy = lambda self, *_: None

    def __init__(self, *pages):
        self.slide_canvas, self.page_renderer = SlideCanvas(), SlideCanvas()
        self.design_pages = [{"items": items, "background": QColor("#ffffff")} for items in pages]
        self.design_index = 0

    def create_slide_image(self, width, height, canvas):
        from PySide6.QtGui import QImage, QPainter
        image = QImage(width, height, QImage.Format.Format_RGB32)
        painter = QPainter(image)
        painter.scale(width / canvas.slide_w, height / canvas.slide_h)
        painter.fillRect(0, 0, canvas.slide_w, canvas.slide_h, canvas.background)
        for item in canvas.items:
            if item.get("type") == "shape":
                painter.fillRect(int(item["x"]), int(item["y"]), int(item["w"]), int(item["h"]), item["color"])
        painter.end()
        return image


canvas = SlideCanvas()


def words(text="Some words", x=100, y=100, w=400, h=80, size=30, colour="#111111", **more):
    return {**canvas.text_item(text, x, y, w, h, size, "left"), "color": QColor(colour), **more}


def block(x, y, w, h, colour="#0b7074", **more):
    return {"type": "shape", "shape": "rectangle", "x": x, "y": y, "w": w, "h": h, "color": QColor(colour),
            "opacity": 100, "font": 20, "text": "", **more}


def test_a_tidy_slide_has_no_issues_and_decoration_may_run_past_the_edge():
    deck = Deck([block(-40, -40, 200, 200), words(x=300, y=200)])
    assert deck.deck_issues() == []


def test_each_issue_is_found_and_put_right():
    deck = Deck([words(x=-200)], [words(colour="#f4f4f4")], [words("A long text " * 12, h=50)],
                [block(1200, 100, 50, 50)], [words("A long text " * 60, h=50, w=300)])
    found = [(number, what) for number, _index, what in deck.deck_issues()]
    assert found == [(0, "outside"), (1, "contrast"), (2, "overflow"), (3, "outside"), (4, "overflow")], found
    deck.fix_issues(deck.deck_issues())
    assert deck.deck_issues() == [], deck.deck_issues()
    assert all(len(page["undo"]) == 1 for page in deck.design_pages)


def test_a_missing_picture_and_locked_objects_are_only_shown():
    picture = {"type": "image", "path": "nowhere.png", "x": 10, "y": 10, "w": 90, "h": 90, "color": QColor("white")}
    deck = Deck([picture, words(x=-200, locked=True)])
    issues = deck.deck_issues()
    assert [what for _n, _i, what in issues] == ["picture", "outside"]
    deck.fix_issues(issues)
    assert deck.deck_issues() == issues and "undo" not in deck.design_pages[0]


def test_followers_take_the_layout_and_are_let_go_again():
    deck = Deck([words(x=50, y=60)], [words(x=300, y=300)], [words(x=310, y=310)])
    first, second, third = deck.design_pages
    deck.follow_layout(first, [second])
    assert (second["items"][0]["x"], second["items"][0]["y"]) == (50, 60) and third["items"][0]["x"] == 310
    deck.follow_layout(first, [])
    assert "follows" not in second and "master_id" not in first       # an ordinary slide: others can be followed again


def test_the_same_object_on_another_slide_is_the_nearest_of_its_kind():
    items = [block(90, 90, 400, 80), words(x=500, y=400), words(x=120, y=110)]
    assert DeckToolsMixin.object_twin(words(), items) == 2
    assert DeckToolsMixin.object_twin({**words(), "type": "table"}, items) == -1


def test_a_tap_takes_the_smaller_object():
    stage = SlideStage(None, 480, True)
    stage.page = {"items": [block(0, 0, 960, 540), words()]}
    assert stage.object_at(QPointF(100, 70)) == 1 and stage.object_at(QPointF(400, 250)) == 0


def test_the_stepper_walks_from_any_number_and_stops_at_the_ends():
    stepper, seen = Stepper(11, "s"), []
    stepper.changed.connect(seen.append)
    stepper.step(1), stepper.step(-1)
    assert seen == [12, 10]
    stepper.value = 1
    stepper.step(-1)
    assert stepper.value == 1


def test_the_tools_words_are_there_in_every_language():
    captions = [*ISSUES.values(), "Match layouts", "Add another slide first.", "Now", "Fix", "Fix all", "Show",
                "Play by itself", "Time per slide", "Remove all", "{0} words", "These pages came in as pictures:",
                "Clicks and keys do not turn pages; Esc ends the show."]
    assert not [caption for caption in captions if caption not in core.LANGUAGE_TABLE]


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
