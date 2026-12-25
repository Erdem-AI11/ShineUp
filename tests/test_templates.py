"""The ready-made presentations: complete, on the slide, translated, and able to change theme.
Run: python tests/test_templates.py, or pytest."""
import os
import sys
from copy import deepcopy
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QRectF  # noqa: E402
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

from app import core  # noqa: E402
from app.charts import draw_chart, qfont, sample_chart  # noqa: E402
from app.templates import TEMPLATES, build_template  # noqa: E402
from app.themes import THEMES, restyle_page, theme  # noqa: E402

LANGUAGES = ("en", "tr", "de", "fr", "es", "it", "pt_BR", "nl")


def broken_words(item):
    """The words of a text that are wider than their box."""
    font = qfont(item["font_family"])
    font.setPixelSize(int(item["font"]))
    font.setWeight(QFont.Weight(item["font_weight"]))
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, item["letter_spacing"])
    metrics = QFontMetricsF(font)
    return [word for word in item["text"].split() if metrics.horizontalAdvance(word) > item["w"]]


def texts(pages):
    return [item for page in pages for item in page["items"] if item["type"] == "text" and not item.get("countdown")]


def test_every_template_has_the_slides_it_promises():
    for name, spec in TEMPLATES.items():
        pages = build_template(name)
        assert len(pages) == spec["slides"], name
        for page in pages:
            for item in page["items"]:
                if item["type"] == "image":
                    assert Path(item["path"]).is_file(), item["path"]


def test_no_word_is_broken_in_any_language():
    try:
        for language in LANGUAGES:
            core.set_ui_language(language)
            for name in TEMPLATES:
                for item in texts(build_template(name)):
                    assert not broken_words(item), (language, name, item["text"])
    finally:
        core.set_ui_language("en")


def test_every_theme_keeps_words_whole_and_the_way_back_restores_sizes():
    for name, spec in TEMPLATES.items():
        pages = build_template(name)
        sizes = [item["font"] for item in texts(pages)]
        for theme_id in THEMES:
            for page in pages:
                restyle_page(page, theme_id)
            for item in texts(pages):
                assert not broken_words(item), (name, theme_id, item["text"])
        for page in pages:
            restyle_page(page, spec["theme"])
        assert [item["font"] for item in texts(pages)] == sizes, name


def test_a_table_follows_the_theme_but_keeps_a_colour_picked_by_hand():
    page = next(p for p in build_template("report") if any(i["type"] == "table" for i in p["items"]))
    mine = deepcopy(page)
    next(i for i in mine["items"] if i["type"] == "table")["fill"] = "#123456"
    for one in (page, mine):
        restyle_page(one, "midnight")
    table, own = (next(i for i in p["items"] if i["type"] == "table") for p in (page, mine))
    assert QColor(table["header_fill"]) == QColor(theme("midnight")["accent"])
    assert own["fill"] == "#123456"


def test_a_bar_is_filled_down_to_its_axis():
    item = sample_chart("column", theme("minimal"))
    item.update(x=0, y=0, w=400, h=300, labels=["A"], series=[{"name": "A", "values": [100]}], colors=["#ff0000"],
                show_legend=False, show_values=False)
    image = QImage(400, 300, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    draw_chart(painter, item, QRectF(0, 0, 400, 300))
    painter.end()
    middle = max(range(400), key=lambda x: sum(image.pixelColor(x, y) == QColor("#ff0000") for y in range(300)))
    red = [y for y in range(300) if image.pixelColor(middle, y) == QColor("#ff0000")]
    assert len(red) > 50 and red == list(range(red[0], red[-1] + 1))


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
