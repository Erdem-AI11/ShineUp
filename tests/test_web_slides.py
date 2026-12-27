"""A page of HTML on a slide. No web view opens here: only what lies around it.
Run: python tests/test_web_slides.py, or pytest."""
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QDropEvent, QImage  # noqa: E402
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
from app import web_slides  # noqa: E402
from app.widgets.web_view import WebBox, WebStage  # noqa: E402
from app.window.main_window import StageOne  # noqa: E402

notes.store().save = lambda: None
ran = []
WebBox.run = lambda self, html, *_rest: ran.append(html)
window = StageOne(None)
window.recovery_dir = room
window.show()
core.set_ui_language("tr")
PAGE = "<!DOCTYPE html>\n<html><head><title>Deneme &amp; sayfa</title></head><body><h1>Merhaba</h1></body></html>"


def code_page():
    window.open_code_page()
    QTest.qWait(150)
    return window.code_page


def test_what_is_html():
    assert web_slides.is_html(PAGE) and web_slides.is_html("  \n<html><body>x</body></html>")
    assert not web_slides.is_html("slayt\nbaşlık Merhaba") and not web_slides.is_html("")
    assert web_slides.title_of(PAGE) == "Deneme & sayfa"
    assert "Merhaba" in web_slides.framed(PAGE) and web_slides.framed(PAGE).lstrip().lower().startswith("<!doctype html>")


def test_the_page_is_shut_in():
    assert "allow-same-origin" not in web_slides.SHELL and "Content-Security-Policy" in web_slides.SHELL
    assert "allow-popups" not in web_slides.SHELL and "allow-top-navigation" not in web_slides.SHELL


def test_pasted_page_becomes_a_slide():
    page = code_page()
    page.editor.replace(PAGE)
    QTest.qWait(500)
    assert page.is_web() and not page.problem.words and page.keys.isHidden() and not ran
    page.create()
    QTest.qWait(300)
    item = window.slide_canvas.items[0]
    assert item["web"]["html"] == PAGE and item["web"]["title"] == "Deneme & sayfa" and len(window.capture_design_page()) == 1
    window.edit_web()
    QTest.qWait(200)
    page.editor.replace(PAGE.replace("Merhaba", "Selam"))
    QTest.qWait(500)
    page.create()
    QTest.qWait(300)
    assert "Selam" in window.slide_canvas.items[0]["web"]["html"]


def test_dropped_file_and_back_to_commands():
    path = room / "sunum.html"
    path.write_text(PAGE, encoding="utf-8")
    page = code_page()
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(path))])
    page.dropEvent(QDropEvent(QPointF(200, 200), Qt.DropAction.CopyAction, data, Qt.MouseButton.LeftButton,
                              Qt.KeyboardModifier.NoModifier))
    QTest.qWait(500)
    assert page.is_web() and page.editor.toPlainText() == PAGE
    page.editor.replace("slayt\nbaşlık A")
    QTest.qWait(500)
    assert not page.is_web() and len(page.script.slides) == 1 and not page.keys.isHidden()


def test_nothing_starts_by_itself():
    from PySide6.QtCore import QRectF
    from PySide6.QtWidgets import QWidget
    strange = PAGE.replace("Merhaba", "Yabancı")
    host = QWidget()
    host.resize(960, 540)
    stage = WebStage(host, lambda: QRectF(host.rect()), None, None, None, lambda: False)
    ran.clear()
    stage.enter([web_slides.new_item(strange, QImage(), (960, 540))], (960, 540))
    assert stage.key is not None and stage.box is None and not ran
    stage.key.click()
    assert ran == [strange] and web_slides.trusted(strange) and not web_slides.trusted(strange + " ")
    stage.close()


def test_saved_and_exported():
    import shine_export
    page = code_page()
    page.editor.replace(PAGE)
    QTest.qWait(500)
    page.create()
    QTest.qWait(300)
    import app.widgets.name_dialog as names
    names.ask_presentation_name = lambda *_: "Web"
    assert window.save_design_project()
    pages = window.project_show_pages(window.active_project_path)
    assert pages[0]["items"][0]["web"]["html"] == PAGE
    assert window.write_pdf(str(room / "a.pdf"), pages) is not False and (room / "a.pdf").stat().st_size > 2000
    picture = QImage(64, 36, QImage.Format.Format_RGB32)
    picture.fill(0xff2040a0)
    pages[0]["items"] = [web_slides.new_item(PAGE, picture, (960, 540))]
    shine_export.write_presentation(room / "a.pptx", pages, window.export_item_png, window.export_shape_caption)
    from zipfile import ZipFile
    assert any("media/" in name for name in ZipFile(room / "a.pptx").namelist())


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
    os._exit(0)
