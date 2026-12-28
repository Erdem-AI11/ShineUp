"""Slide zoom: the picture of a slide on another, kept fresh, flown into and out of in a show."""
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
name_dialog.ask_presentation_name = lambda *k, **m: "Zoom"
from app.window.main_window import StageOne                                # noqa: E402
from PySide6.QtCore import QPointF, QRectF                                # noqa: E402
from PySide6.QtGui import QImage, QPainter, QPixmap                        # noqa: E402
from PySide6.QtTest import QTest                                           # noqa: E402
from app import slide_zoom as Z                                            # noqa: E402
from app.widgets.solo_show import SoloShow                                 # noqa: E402
from app.window.zoom_link import add_zooms, refresh_all                    # noqa: E402

window = StageOne(None)
window.recovery_dir = ROOT / "r"
window.start_blank_slide()
for shade in ("#aa0000", "#00aa00", "#0000aa"):
    window.insert_design_page()
    window.slide_canvas.background = QColor(shade)
    window.capture_design_page()
window.show_design_page(0)


def zooms():
    return [item for item in window.slide_canvas.items if item.get("slide_zoom")]


def test_places_stay_on_the_slide():
    for size in ((960, 540), (540, 960), (720, 540)):
        for ratio in (16 / 9, 9 / 16, 4 / 3):
            for count in (1, 2, 3, 5, 8, 20, 60):
                boxes = [QRectF(*box) for box in Z.places(count, size, ratio)]
                assert len(boxes) == count and all(QRectF(0, 0, *size).contains(box) for box in boxes), (size, ratio, count)
                assert all(abs(box.width() / box.height() - ratio) < .01 for box in boxes)
                assert not any(a.intersects(b) for n, a in enumerate(boxes) for b in boxes[:n])


def test_added_and_kept_fresh():
    w = window
    add_zooms(w, [1, 2, 3])
    assert len(zooms()) == 3 and [Z.target_of(item, w.design_pages) for item in zooms()] == [1, 2, 3]
    old = [item["path"] for item in zooms()]
    w.design_pages[2]["background"] = QColor("#123456")
    refresh_all(w)
    new = [item["path"] for item in zooms()]
    assert [a == b for a, b in zip(old, new)] == [True, False, True]
    refresh_all(w)
    assert [item["path"] for item in zooms()] == new
    image = w.render_design_page(w.design_pages[0], 960, 540)
    middle = QRectF(zooms()[1]["x"], zooms()[1]["y"], zooms()[1]["w"], zooms()[1]["h"]).center().toPoint()
    assert image.pixelColor(middle).name() == "#123456"


def test_two_slides_that_show_each_other_come_to_rest():
    pages = [{"items": [], "background": QColor("#111111"), "cue_id": "a"}, {"items": [], "background": QColor("#eeeeee"), "cue_id": "b"}]
    render = window.render_design_page
    for here, there in ((0, 1), (1, 0)):
        pages[here]["items"].append(Z.make(pages[there], (10, 10, 160, 90), render))
    Z.refresh(pages[0]["items"], pages, render)
    Z.refresh(pages[1]["items"], pages, render)
    assert not Z.refresh(pages[0]["items"], pages, render) and not Z.refresh(pages[1]["items"], pages, render)


def test_the_show_flies_in_and_comes_back():
    pages = window.design_pages
    show = SoloShow(window, pages, 0)
    show.resize(960, 540)

    def tap(item):
        assert show.follow_link(QPointF(item["x"] + item["w"] / 2, item["y"] + item["h"] / 2))
    first, second, third = [item for item in pages[0]["items"] if item.get("slide_zoom")]
    tap(second)
    assert show.index == 2
    show.go(1)
    assert show.index == 0                                        # back where the picture is
    tap(first)
    show.go(-1)
    assert show.index == 0
    tap(first)
    show.go_to(3)                                                 # gone elsewhere by hand: no way back is left over
    show.go(1)
    assert show.at_end and not show.zoom_trail.steps
    show.go(-1)
    show.go_to(0)
    second["slide_zoom"]["back"] = False
    tap(second)
    show.go(1)
    assert show.index == 3
    second["slide_zoom"]["back"] = True
    show.go_to(0)
    tap(third)                                                    # the last slide: still back, not the end
    show.go(1)
    assert show.index == 0 and not show.at_end
    show.reject()


def test_the_flight_begins_and_ends_on_the_whole_slide():
    old, new = QPixmap(1000, 600), QPixmap(1000, 600)
    old.fill(QColor("#ff0000"))
    new.fill(QColor("#0000ff"))
    view, slide, place = QRectF(0, 0, 1000, 600), QRectF(0, 18, 1000, 563), QRectF(.6, .5, .3, .3)

    def frame(t, outwards):
        image = QImage(1000, 600, QImage.Format.Format_RGB32)
        painter = QPainter(image)
        Z.paint(painter, t, *((new, old) if outwards else (old, new)), view, slide, place, outwards)
        painter.end()
        return [image.pixelColor(x, y).name() for x, y in ((5, 25), (994, 574), (500, 300), (750, 390))]
    assert frame(0, False) == frame(1, True) == ["#ff0000"] * 4
    assert frame(1, False) == frame(0, True) == ["#0000ff"] * 4
    half = frame(.5, False)
    assert half[0] == "#ff0000" and half[3] == "#0000ff" and half == frame(.5, True)


def test_the_words_are_there():
    assert all(words in core.LANGUAGE_TABLE for words in ("Slide zoom", "Come back here afterwards"))
    QTest.qWait(1)


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name, flush=True)
    os._exit(0)
