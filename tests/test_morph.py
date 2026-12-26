"""The morph transition: which objects are the same, and what is drawn on the way.
Run: python tests/test_morph.py, or pytest."""
import os
import sys
from copy import deepcopy
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from app.graphics import TRANSITIONS  # noqa: E402
from app.morph import Morph, Scene, pairs, settle, settled_page, style_of  # noqa: E402
from app.widgets.canvas import SlideCanvas  # noqa: E402

W, H = 960, 540


def text(words, x, y, size=40, w=400, **more):
    return {"type": "text", "text": words, "x": x, "y": y, "w": w, "h": 60, "font": size, "color": QColor("#203040"),
            "alignment": "left", "opacity": 100, **more}


def shape(kind, x, y, w, h, color="#e4572e", **more):
    return {"type": "shape", "shape": kind, "x": x, "y": y, "w": w, "h": h, "color": QColor(color), "opacity": 100,
            "text": "", "font": 24, **more}


def page(*items, ground="#ffffff"):
    return {"background": QColor(ground), "items": list(items)}


def drawn(what, t=None):
    image = QImage(W, H, QImage.Format.Format_RGB32)
    image.fill(what["background"] if t is None else QColor("black"))
    painter = QPainter(image)
    painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
    if t is None:
        canvas = SlideCanvas()
        canvas.items, canvas.background, canvas.background_style = what["items"], what["background"], what.get("background_style")
        canvas.draw_scene(painter, False, still=True)
    else:
        what.paint(painter, t, QRectF(image.rect()))
    painter.end()
    return image


def morph(a, b):
    return Morph(Scene.of_page(a), W).meet(Scene.of_page(b, coming=True))


def apart(one, two):
    """The largest difference of a colour, once a pixel's edge is left out."""
    one, two = (i.scaled(W // 6, H // 6, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation) for i in (one, two))
    return max(abs(p - q) for y in range(one.height()) for x in range(one.width())
               for p, q in zip(one.pixelColor(x, y).getRgb()[:3], two.pixelColor(x, y).getRgb()[:3]))


def full():
    a = page(shape("rectangle", 60, 300, 180, 180, radius=.1, text="One", font=40), shape("circle", 700, 60, 200, 200, "#12403c"),
             text("The solar system", 60, 60, 48, 500), text("Eight planets", 60, 130, 24),
             {"type": "line", "shape": "line", "x": 600, "y": 480, "w": 200, "h": -80, "color": QColor("#333333"), "thickness": 4, "opacity": 100},
             shape("rectangle", 560, 320, 220, 140, "#ffffff", fill_style="glass", radius=.15), ground="#eef4f2")
    b = deepcopy(a)
    i = b["items"]
    i[0].update(x=640, y=60, w=260, h=140, color=QColor("#3355dd"), radius=.4, rotation=20)
    i[1].update(shape="star", x=60, y=320, w=300, h=160, color=QColor("#8a2be2"))
    i[2].update(x=300, y=430, font=72, w=640)
    i[3].update(text="Eight large planets", x=60, y=40)
    i[4].update(x=100, y=300, w=500, h=60, color=QColor("#dd2222"))
    i[5].update(x=380, y=120, opacity=60)
    b["background"] = QColor("#fdf3e4")
    return a, b


def test_it_begins_and_ends_as_the_slides_are():
    a, b = full()
    for one, two in ((a, b), (b, a), (a, a)):
        made = morph(one, two)
        assert apart(drawn(made, 0.0), drawn(one)) <= 32
        assert apart(drawn(made, 1.0), drawn(two)) <= 32


def test_a_shape_flows_to_its_place_size_and_colour():
    a, b = page(shape("rectangle", 0, 0, 200, 200, "#ff0000")), page(shape("rectangle", 400, 200, 400, 200, "#0000ff"))
    half = drawn(morph(a, b), .5)
    assert half.pixelColor(350, 200).getRgb()[:3] in ((127, 0, 127), (128, 0, 128), (127, 0, 128), (128, 0, 127))
    assert half.pixelColor(190, 200) == QColor("white") and half.pixelColor(510, 200) == QColor("white")
    assert half.pixelColor(202, 102).blue() in (127, 128) and half.pixelColor(100, 50) == QColor("white")


def test_one_shape_turns_into_another():
    a, b = page(shape("circle", 100, 100, 200, 200, "#000000")), page(shape("square", 100, 100, 200, 200, "#000000"))
    made, corner = morph(a, b), (108, 108)
    assert drawn(made, 0.0).pixelColor(*corner) == QColor("white") and drawn(made, 1.0).pixelColor(*corner) == QColor("black")
    assert drawn(made, .5).pixelColor(200, 200) == QColor("black") and len(made.tracks) == 1


def test_the_same_things_are_found():
    title, note = text("Title", 0, 0), text("A note", 0, 100)
    a = [title, note, shape("circle", 0, 0, 50, 50), shape("circle", 500, 0, 50, 50, "#00ff00")]
    b = [shape("circle", 400, 300, 90, 90, "#00ff00"), {**note, "x": 500}, {**title, "y": 400}, shape("circle", 10, 0, 50, 50)]
    assert sorted(pairs(a, b)) == [(0, 2), (1, 1), (2, 3), (3, 0)]
    assert pairs([text("Whales", 0, 0)], [text("Income in March", 500, 400)]) == []
    ink = {"type": "stroke", "points": [[0, 0], [1, 1]], "x": 0, "y": 0, "w": 9, "h": 9, "color": QColor("red")}
    assert pairs([ink] * 300, [{**ink, "x": 5}] * 300) == [(n, n) for n in range(300)]


def test_what_stands_still_is_one_picture_and_the_rest_fades():
    a = page(text("One", 0, 0), text("Two", 0, 100), shape("star", 700, 300, 100, 100))
    b = page(text("One", 0, 0), text("Two", 0, 100), shape("circle", 300, 300, 100, 100, "#0000ff"), text("Quite new", 0, 300))
    made = morph(a, b)
    assert [getattr(track, "way", "") for track in made.tracks] == ["stays", "goes", "comes"]
    assert drawn(made, .5).pixelColor(0, 539) == QColor("white")


def test_what_changes_places_does_it_halfway():
    one, two = text("One", 0, 0, 120), shape("rectangle", 0, 0, 300, 200, "#0000ff", role="card")
    gone = shape("star", 20, 20, 200, 150, "#ffcc00")
    a, b = page(two, one, gone), page(one, two)
    made = morph(a, b)
    assert apart(drawn(made, 0.0), drawn(a)) <= 32 and apart(drawn(made, 1.0), drawn(b)) <= 32
    assert made.tracks is not made.late and morph(a, a).tracks is not None


def test_what_is_there_does_not_come_in_again():
    old = page(text("One", 0, 0, entry_effect="fade"))
    new = page(text("One", 200, 0, entry_effect="fade"), text("Next", 0, 200, entry_effect="fade"),
               shape("star", 0, 0, 50, 50, entry_effect="fade", entry_start="click"))
    shown = settled_page(old, new)["items"]
    assert ["entry_effect" in item for item in shown] == [False, True, True] and "entry_effect" in new["items"][0]
    old["items"].append(shape("star", 0, 0, 50, 50))
    assert "entry_effect" in settle(old["items"], new["items"])[2]             # it waits for its click
    assert len(Scene.of_page(settled_page(old, new), coming=True).items) == 1


def test_one_step_back_runs_it_backwards():
    pages = [{"transition": "fade"}, {"transition": "morph"}, {"transition": "push"}]
    assert style_of(pages, 0, 1) == "morph" and style_of(pages, 1, 0) == "morph"
    assert style_of(pages, 2, 1) == "morph" and style_of(pages, 2, 0) == "fade" and style_of(pages, 1, 2) == "push"


def test_it_is_free():
    from app import pro
    assert "morph" in TRANSITIONS and "morph" not in pro.TRANSITIONS


def test_another_slide_shape_cannot_flow():
    try:
        morph(page(), {**page(), "size": "portrait"})
    except ValueError:
        return
    raise AssertionError


def test_the_video_has_it():
    import shine_video
    a, b = full()
    b["transition"] = "morph"
    b["items"][2]["entry_effect"] = "fade"
    slides = shine_video.plan([a, b], 1)
    assert slides[1][2] == "morph" and "entry_effect" not in slides[1][0]["items"][2]
    images = list(shine_video.frames(slides, lambda what, ms: drawn(what), fps=10))
    assert len(images) == 29 and apart(images[10], drawn(a)) < apart(images[10], drawn(b)) and apart(images[18], drawn(b)) <= 32
    assert apart(images[14], drawn(a)) > 60 and apart(images[14], drawn(b)) > 60


def test_powerpoint_keeps_it():
    from pptx import Presentation

    import shine_export
    import shine_import
    slide = Presentation().slides.add_slide(Presentation().slide_layouts[6])
    shine_export._set_transition(slide, "morph")
    assert shine_import.read_transition(slide._element) == "morph"


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
