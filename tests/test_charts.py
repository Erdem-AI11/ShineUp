"""Every chart type: drawn with odd numbers, chosen from the pictures, changed, and to PowerPoint and back."""
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QComboBox  # noqa: E402

import app.core as core  # noqa: E402

ROOM = Path(tempfile.mkdtemp())
core.PROJECTS_DIR = ROOM / "p"
core.PROJECTS_DIR.mkdir()
core.SETTINGS_FILE = ROOM / "s.json"
core.USER_DATA_DIR = ROOM
core.SETTINGS_FILE.write_text(json.dumps({"language": "tr", "theme_mode": "dark", "animations_enabled": False}))
application = QApplication.instance() or QApplication([])
import app.widgets.notifications as notes  # noqa: E402
from app.chart_forms import tiles  # noqa: E402
from app.charts import CHART_KINDS, CHART_NAMES, draw_chart, nice_ticks, sample_chart  # noqa: E402
from app.window.main_window import StageOne  # noqa: E402

notes.store().save = lambda: None


def picture(item, wide=440, tall=252):
    image = QImage(wide, tall, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    draw_chart(painter, item, QRectF(0, 0, wide, tall))
    assert painter.isActive()
    painter.end()
    return image


def test_every_kind_with_odd_numbers():
    blank = picture({"labels": [], "series": []}, 1, 1)
    assert not blank.isNull()
    columns = ([0, 0, 0, 0], [None] * 4, [-5, 3, -8, 2], [1e9, 2, 3, 4], [.001, .002, .003, .004], [7, None, 7, 7])
    for kind in CHART_KINDS:
        assert picture(sample_chart(kind)) != picture({**sample_chart(kind), "series": []}), kind
        for values in columns:
            for several in (1, 3):
                for wide, tall in ((440, 252), (90, 60), (12, 9), (900, 80)):
                    item = sample_chart(kind)
                    item.update(labels=list("abcd"), series=[{"name": "s", "values": list(values)} for _ in range(several)])
                    picture(item, wide, tall)
        one = sample_chart(kind)
        one.update(labels=["a"], series=[{"name": "", "values": [5]}])
        picture(one)
        many = sample_chart(kind)
        many.update(labels=[f"a long category {n}" for n in range(40)], series=[{"name": "s", "values": list(range(40))}] * 8)
        picture(many)


def test_the_sums():
    boxes = tiles([6, 6, 4, 3, 2, 2, 1], QRectF(0, 0, 600, 400))
    for value, box in zip([6, 6, 4, 3, 2, 2, 1], boxes):
        assert abs(box.width() * box.height() - value * 10000) < 1
        assert QRectF(-.01, -.01, 600.02, 400.02).contains(box)
    assert all(not a.adjusted(.01, .01, -.01, -.01).intersects(b.adjusted(.01, .01, -.01, -.01))
               for n, a in enumerate(boxes) for b in boxes[n + 1:])
    from app.charts import _spans
    assert _spans([{"values": [40.0, 25.0, -15.0, None]}], 4, "waterfall") == [[(0, 40), (40, 65), (65, 50), None, (0, 50)]]
    assert _spans([{"values": [1.0]}, {"values": [3.0]}], 1, "percent") == [[(0, 25)], [(25, 100)]]
    assert _spans([{"values": [5.0]}, {"values": [-2.0]}, {"values": [1.0]}], 1, "stacked") == [[(0, 5)], [(0, -2)], [(5, 6)]]
    assert nice_ticks(2000, 2020, zero=False)[0] == 2000 and nice_ticks(3, 50, zero=False)[0] == 0


def test_nothing_is_left_out():
    """Each name has its swatch, each colour is its own, bars are never lost."""
    from app.charts import chart_colors
    assert len({c.name() for c in chart_colors({}, 18)}) == 18
    names = ["Last year's results", "This year's results", "Next year's target", "A fourth long name"]
    for kind in ("column", "bar", "line", "stacked"):
        item = sample_chart(kind)
        item.update(labels=["a", "b"], show_values=False, series=[{"name": n, "values": [3, 4]} for n in names])
        image = picture(item, 360, 230)
        below = {image.pixelColor(x, y).name() for x in range(360) for y in range(165, 230)}
        assert {c.name() for c in chart_colors(item)[:4]} <= below, kind
    for kind in ("bar", "column"):
        item = sample_chart(kind)
        item.update(labels=[str(n) for n in range(12)], show_values=False, series=[{"name": "", "values": [1200 + 100 * n for n in range(12)]}])
        image, blue = picture(item, 360, 230), chart_colors(item)[0].name()
        line = [image.pixelColor(100, y).name() == blue for y in range(230)] if kind == "bar" else [
            image.pixelColor(x, 190).name() == blue for x in range(360)]
        assert sum(b and not a for a, b in zip(line, line[1:])) == 12, kind


def test_powerpoint_and_back():
    import shine_export
    import shine_import
    from pptx import Presentation
    deck, went = Presentation(), []
    for kind in CHART_KINDS:
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        if shine_export._add_chart(slide, sample_chart(kind), 20, 20, 600, 340):
            went.append((kind, len(deck.slides) - 1))
    assert {k for k in CHART_KINDS} - {k for k, _ in went} == {"half", "radial", "funnel", "treemap", "waterfall"}
    path = ROOM / "charts.pptx"
    deck.save(path)
    slides = list(Presentation(path).slides)
    for kind, n in went:
        back, before = {}, sample_chart(kind)
        assert shine_import.read_chart(slides[n].shapes[0].chart, back, 1 / 12700), kind
        assert back["chart"] == kind, (kind, back["chart"])
        assert [s["values"] for s in back["series"]] == [s["values"] for s in before["series"]], kind
        assert [c.upper() for c in back["colors"][:1]] == before["colors"][:1], kind


def test_in_the_editor():
    window = StageOne(None)
    window.recovery_dir = ROOM
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    window.resize(1360, 820)
    window.show()
    core.set_ui_language("tr")
    window.start_blank_slide()
    window.close_look_drawers()
    QTest.qWait(300)
    window.pages.setCurrentWidget(window.designer_page)
    canvas = window.slide_canvas
    canvas.items.clear()
    assert list(window.chart_grid.tiles) == list(CHART_KINDS)
    for kind, tile in window.chart_grid.tiles.items():
        tile.click()
        assert canvas.items[-1]["chart"] == kind
    core.set_ui_language("tr")
    canvas.items[:] = [sample_chart("column")]
    canvas.set_selection([0])
    assert window.chart_kind_button.isVisibleTo(window) and canvas.chart_kind() == "column"
    before = json.dumps(canvas.items[0]["series"])
    menu = window.chart_kind_menu(window.chart_kind_button)
    grid = menu.actions()[0].defaultWidget()
    menu.aboutToShow.emit()
    assert [k for k, t in grid.tiles.items() if t.isChecked()] == ["column"]
    grid.tiles["stacked"].click()
    assert canvas.chart_kind() == "stacked" and json.dumps(canvas.items[0]["series"]) == before
    window.undo_design()
    assert canvas.items[0]["chart"] == "column"
    canvas.set_selection([0])
    canvas.items[0]["locked"] = True
    canvas.change_chart_kind("pie")
    assert canvas.items[0]["chart"] == "column"
    canvas.items[0].pop("locked")

    from PySide6.QtCore import QTimer
    seen = {}

    def in_the_table():
        dialog = window._chart_dialog
        box = dialog.findChild(QComboBox, "chartKind")
        assert box.count() == len(CHART_KINDS)
        note = dialog.findChild(object, "chartNote")
        for kind in CHART_KINDS:
            box.setCurrentIndex(box.findData(kind))
            seen[kind] = (note.isVisibleTo(dialog), note.text())
        dialog.accept()

    later = QTimer(window)
    later.setSingleShot(True)
    later.timeout.connect(in_the_table)
    later.start(50)
    assert window.edit_chart(0)
    assert canvas.items[0]["chart"] == CHART_KINDS[-1]
    assert not seen["column"][0] and seen["pie"][0] and seen["scatter"][0] and seen["pie"][1] != seen["scatter"][1], seen


def test_numbers_as_the_language_writes_them():
    from PySide6.QtCore import QLocale
    from app.charts import number_text
    from app.window.editor_charts import parse_number
    before = QLocale()
    try:
        for code, words in (("tr", "23,1"), ("en", "23.1")):
            QLocale.setDefault(QLocale(code))
            assert number_text(23.1) == words and number_text(9.0) == "9" and number_text(-0.25) == "-0" + words[2] + "25"
            for value in (23.1, 1234.5, -0.25, 12000):
                assert parse_number(number_text(value)) == value            # the data window reads back what it shows
    finally:
        QLocale.setDefault(before)


def test_words_are_translated():
    known = {line.split("\t")[0] for line in (Path(core.__file__).parents[1] / "assets/ui_languages.tsv").read_text("utf8").splitlines()}
    assert set(CHART_NAMES.values()) <= known, set(CHART_NAMES.values()) - known


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name, flush=True)
    os._exit(0)
