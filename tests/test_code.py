"""Code on a slide, slides from commands, and slides of any shape.
Run: python tests/test_code.py, or pytest."""
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QColor, QDropEvent, QImage  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import app.core as core  # noqa: E402

room = Path(tempfile.mkdtemp())
core.PROJECTS_DIR = room / "projects"
core.PROJECTS_DIR.mkdir()
core.SETTINGS_FILE = room / "settings.json"
core.SETTINGS_FILE.write_text(json.dumps({"language": "tr"}))
core.USER_DATA_DIR = room
app = QApplication.instance() or QApplication([])
import app.widgets.notifications as notes  # noqa: E402
from app.window.main_window import StageOne  # noqa: E402

notes.store().save = lambda: None
window = StageOne(None)
window.recovery_dir = room
window.show()
core.set_ui_language("tr")

from app.code_colours import LANGUAGES, SUFFIXES, language_of, parts, read_code  # noqa: E402
from app.code_items import new_code, read_focus  # noqa: E402
from app.slide_script import COMMANDS, KNOWN, Script, build, example, snippet  # noqa: E402
from app.slide_size import size_value, slide_size  # noqa: E402

SHAPES = (None, "portrait", [720, 540], [540, 540], [1620, 540], [540, 1620])


def dropped(widget, path):
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(path))])
    widget.dropEvent(QDropEvent(QPointF(20, 20), Qt.DropAction.CopyAction, data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))


def test_colours_stay_inside_the_text_in_every_language():
    texts = ["", "x", "'", '"""', "/*", "<a href='x", "# a\nb", "def f(x):\n    return 'a' + 1.5  # ç😀\n", "<!-- a\n<b c=\"d\">e</b>", "\\", "`${a}`\n"]
    for lang in LANGUAGES:
        for text in texts:
            end = 0
            for first, last, _kind in parts(text, lang):
                assert end <= first < last <= len(text), (lang, text)
                end = last
    kinds = {kind for _a, _b, kind in parts("def f(x):\n    return 'a' + 1  # c", "python")}
    assert {"keyword", "string", "number", "comment"} <= kinds
    assert SUFFIXES[".py"] == "python" and language_of("html") == "html"


def test_only_text_files_are_read():
    good, bad, large = room / "a.py", room / "b.py", room / "c.py"
    good.write_text("print('ş')", encoding="utf-8")
    bad.write_bytes(b"MZ\0\0\1")
    large.write_text("x" * 300_000)
    assert read_code(good) == "print('ş')" and read_code(bad) is None and read_code(large) is None


def test_commands_in_both_languages_and_without_turkish_letters():
    for name, words in COMMANDS.items():
        assert all(KNOWN[__import__("app.icon_library", fromlist=["folded"]).folded(word)] == name for word in words)
    one = Script("SLAYT\nBaslik A\n- b\n- c\nsutun\nmetin d")
    other = Script("slide\ntitle A\n- b\n- c\ncolumn\ntext d")
    assert not one.wrong and not other.wrong and repr(build(one)) == repr(build(other))


def test_wrong_lines_are_named_and_the_rest_still_comes():
    read = Script("slayt\nbaslk A\nşekil bilinmeyen\ntablo\na | b\nresim yok.png\nson")
    assert [line for line, _words in read.wrong] == [1, 2, 5, 6] and "başlık" in read.wrong[0][1]
    assert [item["type"] for item in build(read)[0]["items"]] == ["table"]
    assert "son" in Script("slayt\nkod python\nx").wrong[0][1]


def test_a_text_can_not_reach_outside_the_slides(asked=[]):
    from PySide6.QtGui import QImageReader
    picture = room / "resim.png"
    image = QImage(40, 20, QImage.Format.Format_RGB32)
    image.fill(QColor("red"))
    image.save(str(picture))
    real, places = Path.is_file, []
    Path.is_file = lambda self: (places.append(str(self)), real(self))[1]
    try:
        for name in (r"\\server\share\a.png", "//server/a.png", "http://a.b/c.png", "file://server/a.png", r"..\resim.png", r"\\?\UNC\s\a.png", r"\a.png"):
            assert Script(f"slayt\nresim {name}", room).wrong, name
        assert not places                                        # not even looked for
    finally:
        Path.is_file = real
    assert not Script(f"slayt\nresim {picture}").wrong and not Script("slayt\nresim resim.png", room).wrong
    code = "__import__('os').system('calc')"
    page = build(Script(f"slayt\nkod python\n{code}\nson"))[0]
    assert page["items"][0]["text"] == code
    assert QImageReader(str(picture)).canRead()


def test_everything_stays_on_the_slide_in_every_size():
    text = ("slayt\nbaşlık Uzun bir başlık ki satıra sığmasın diye uzadıkça uzuyor\naltbaşlık Alt\n" + "- Bir madde daha\n" * 9 + "sütun\nkod python\n"
            + "print(1)\n" * 30 + "son\ngrafik pasta\nElma = 3\nArmut = 5\nslayt\nşekil yıldız kırmızı\nsimge roket\ntablo\na | b\n1 | 2\nsütun\nmetin x\n" + example())
    read = Script(text)
    assert not read.wrong, read.wrong
    for size in SHAPES:
        wide, tall = slide_size({"size": size})
        for page in build(read, size):
            assert slide_size(page) == (wide, tall)
            for item in page["items"]:
                assert item["x"] >= -1 and item["y"] >= -1 and item["x"] + item["w"] <= wide + 1 and item["y"] + item["h"] <= tall + 1, (size, item)


def test_every_button_writes_something_that_works():
    for language in ("tr", "en"):
        core.set_ui_language(language)
        assert not Script(example()).wrong
        for command in ("slide", "title", "text", "list", "code", "table", "chart", "shape", "icon", "column", "background", "notes"):
            read = Script("slide\n" + snippet(command).lstrip("\n"))
            assert not read.wrong, (language, command, read.wrong)
    core.set_ui_language("tr")


def test_the_page_makes_a_presentation_in_its_size():
    window.open_code_page()
    QTest.qWait(50)
    page = window.code_page
    page.editor.replace("slayt\nbaşlık Selam\n\nslayt\n- bir")
    page.set_size([720, 540])
    page.draw()
    assert len(page.slides.pages) == 2 and abs(page.slides.box.width() * 3 - page.slides.box.height() * 4) <= 4
    page.go_to(1)
    assert page.editor.textCursor().blockNumber() == 4 and page.slides.current == 1
    code = room / "deneme.py"
    code.write_text("end\nprint(1)\n", encoding="utf-8")
    dropped(page, code)
    page.draw()
    assert not page.script.wrong and page.slides.pages[1]["items"][-1]["lang"] == "python"
    assert page.slides.pages[1]["items"][-1]["text"] == "end\nprint(1)"
    page.make_button.click()
    assert window.pages.currentWidget() is window.create_page and window.deck_size() == [720, 540]
    assert (window.slide_canvas.slide_w, window.slide_canvas.slide_h) == (720, 540) and len(window.design_pages) == 2
    window.start_blank_slide()
    assert window.slide_canvas.slide_w == 960
    page.keep()
    kept = json.loads(page.store().read_text(encoding="utf-8"))
    assert kept["size"] == [720, 540] and "Selam" in kept["text"]


def test_a_file_of_commands_takes_the_place_of_the_text():
    window.open_code_page()
    file = room / "sunum.txt"
    file.write_text("slide\ntitle From a file\n", encoding="utf-8")
    dropped(window.code_page, file)
    assert window.code_page.editor.toPlainText().startswith("slide\ntitle From a file")
    window.code_page.editor.undo()
    assert "Selam" in window.code_page.editor.toPlainText()


def test_a_code_file_dropped_on_a_slide_and_kept():
    window.start_blank_slide()
    canvas = window.slide_canvas
    canvas.items.clear()
    file = room / "site.html"
    file.write_text("<b>Merhaba</b>\n", encoding="utf-8")
    window.drop_code_file(str(file), 300, 200)
    item = canvas.items[-1]
    assert item["type"] == "code" and item["lang"] == "html" and "Merhaba" in item["text"]
    window.capture_design_page()
    kept = json.loads(json.dumps(window.snapshot_page(window.design_pages[window.design_index])))["items"][-1]
    assert all(kept[key] == item[key] for key in ("text", "lang", "look", "font"))


def test_code_that_is_being_written_is_not_drawn_twice():
    from PySide6.QtGui import QImage, QPainter
    import app.code_items as code_items
    window.start_blank_slide()
    canvas = window.slide_canvas
    canvas.items[:] = [new_code(40, 60, 400, 200, "a = 1", "python", "light"), new_code(40, 300, 400, 200, "b = 2", "python", "light")]
    told, paint = [], code_items.paint_code
    code_items.paint_code = lambda painter, item, rect, focus=0.0, writing=None: told.append((item["text"], bool(writing)))
    try:
        canvas.start_code_edit(1)
        told.clear()
        picture = QImage(960, 540, QImage.Format.Format_RGB32)
        painter = QPainter(picture)
        canvas.draw_scene(painter, True)
        painter.end()
    finally:
        code_items.paint_code = paint
        canvas.finish_inline_edit()
    assert told == [("a = 1", False), ("b = 2", True)], told


def test_code_being_written_keeps_its_lines_when_it_grows():
    """Ctrl + wheel over the open typing box makes the whole box larger: letters, lines and numbers together."""
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QWheelEvent
    from app.code_items import laid
    window.start_blank_slide()
    canvas = window.slide_canvas
    item = canvas.add_code("\n".join(f"line_{n} = {n} * 2" for n in range(1, 16)))
    canvas.start_code_edit(0)
    QTest.qWait(50)
    editor = canvas.code_editor

    def fits():
        made, scale = laid(item), canvas.width() / canvas.slide_w
        letters = editor.document().defaultFont()
        assert letters.family() == "Consolas" and abs(letters.pointSizeF() * editor.logicalDpiY() / 72 - made.size * scale) < .1
        assert abs(editor.x() - (item["x"] + made.left) * scale) <= 1 and abs(editor.y() - (item["y"] + made.pad) * scale) <= 1
        lines = editor.document().documentLayout()
        for number in (4, 14):
            assert abs(lines.blockBoundingRect(editor.document().findBlockByNumber(number)).y() - number * made.row * scale) <= 1.5

    def wheel(steps):
        for _ in range(abs(steps)):
            at = QPointF(editor.viewport().rect().center())
            QApplication.sendEvent(editor.viewport(), QWheelEvent(
                at, QPointF(editor.viewport().mapToGlobal(at.toPoint())), QPoint(), QPoint(0, 120 if steps > 0 else -120),
                Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier, Qt.ScrollPhase.NoScrollPhase, False))
    fits()
    wide, size = item["w"], laid(item).size
    wheel(4)
    assert item["w"] > wide * 1.3 and laid(item).size > size * 1.3
    fits()
    wheel(-9)
    assert item["w"] < wide * .8 and canvas.code_writing() is item
    fits()
    canvas.finish_inline_edit()


def test_the_line_numbers_follow_long_code_while_it_is_written():
    window.start_blank_slide()
    canvas = window.slide_canvas
    canvas.add_code("\n".join(f"line_{n}" for n in range(1, 90)))
    canvas.start_code_edit(0)
    QTest.qWait(50)
    editor = canvas.code_editor
    bar = editor.verticalScrollBar()
    assert bar.maximum() > 0
    seen = []
    for value in (0, bar.maximum()):
        bar.setValue(value)
        seen.append(round(editor.moved_up() * canvas.width() / canvas.slide_w))
    assert seen == [0, bar.maximum()]
    canvas.finish_inline_edit()


def test_lines_to_highlight():
    assert read_focus("1-3, 5") and not read_focus("abc")


def test_powerpoint_and_back_in_every_size():
    import shine_export
    import shine_import
    for number, size in enumerate(SHAPES):
        item = new_code(40, 60, 400, 200, "def f():\n    return 'ş'\n\nf()", "python", "light")
        page = {"background": QColor("white"), "items": [item], **({"size": size} if size else {})}
        file = room / f"kod{number}.pptx"
        shine_export.write_presentation(file, [page], lambda *_: (None, 0, 0, 0, 0), lambda item: (24, QColor("black")))
        back = shine_import.read_presentation(str(file))[0][0]
        assert slide_size(back) == slide_size(page), size
        came = back["items"][0]
        assert came["type"] == "code" and all(came[key] == item[key] for key in ("text", "lang", "look")), (size, came)
        assert abs(came["x"] - 40) <= 1 and abs(came["w"] - 400) <= 1


def test_sizes():
    assert size_value(16, 9) is None and size_value(9, 16) == "portrait" and size_value(4, 3) == [720, 540]
    for bad in ([1, 1], [540, 9999], ["a", "b"], "x", [540], 7, [float("nan"), 540]):
        assert slide_size({"size": bad}) == (960, 540)


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
    sys.stdout.flush()
    os._exit(0)
