"""What comes onto a slide from elsewhere: slides of another presentation, words and pictures copied in another program,
and a YouTube video."""
import faulthandler
import json
import os
import re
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
core.SETTINGS_FILE.write_text(json.dumps({"language": "en", "theme_mode": "light", "animations_enabled": False, "confirm_close_tab": False}))

from PySide6.QtCore import QMimeData, QPoint, Qt, QTimer, QUrl             # noqa: E402
from PySide6.QtGui import QColor, QImage                                   # noqa: E402
from PySide6.QtTest import QTest                                           # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox                    # noqa: E402

app = QApplication([])
faulthandler.dump_traceback_later(100, exit=True)
import app.widgets.name_dialog as name_dialog                              # noqa: E402
import app.widgets.notifications as notifications                          # noqa: E402
notifications.store().save = lambda: None
from app import vault, video_links                                         # noqa: E402
from app.widgets.video_link_window import VideoLinkWindow                  # noqa: E402
from app.window.main_window import StageOne                                # noqa: E402

said = []
for kind in ("warning", "critical", "information"):
    setattr(QMessageBox, kind, staticmethod(lambda *words, **_: said.append(str(words[2]))))
WIN = StageOne(None)
WIN.recovery_dir = ROOT / "r"
WIN.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
WIN.resize(1300, 800)
WIN.show()
SIGN = "aqz-KE-bpKQ"


def text(words, **more):
    return {"type": "text", "text": words, "x": 40, "y": 40, "w": 400, "h": 80, "font": 36, "color": QColor("#202020"), "opacity": 100, **more}


def picture(path, color="#aa3322"):
    image = QImage(90, 60, QImage.Format.Format_RGB32)
    image.fill(QColor(color))
    image.save(str(path))
    return str(path)


def deck(name, *slides):
    name_dialog.ask_presentation_name = lambda *k, **m: name
    WIN.start_blank_slide()
    for number, items in enumerate(slides):
        if number:
            WIN.insert_design_page()
        WIN.slide_canvas.items.extend(items)
    assert WIN.save_design_project()
    return WIN.active_project_path


def close_all():
    for index in range(WIN.workspace_tabs.count() - 1, 0, -1):
        WIN.saved_signatures.clear()
        WIN.close_workspace_tab(index)
    WIN.active_project_path = None


def in_window(what):
    """Does `what` in the window that opens next."""
    def run():
        try:
            what(*WIN.slides_window)
        except BaseException:
            import traceback
            traceback.print_exc()
            sys.stderr.flush()
            os._exit(1)
    QTimer.singleShot(50, run)
    WIN.take_slides()


def test_slides_from_another_presentation():
    WIN.start_blank_slide()
    WIN.take_slides()
    assert said.pop() == "There is no other presentation yet."
    close_all()
    old = deck("Old", [text("one")],
               [{**text(""), "type": "image", "path": picture(ROOT / "a.png"), "w": 90, "h": 60}], [text("three")])
    cue = "c" * 32
    pages = WIN.design_pages
    pages[2]["cue_id"], pages[1]["cue_id"] = cue, "d" * 32
    WIN.show_design_page(0)
    WIN.slide_canvas.items[0]["link"] = {"kind": "slide", "cue": cue}
    WIN.slide_canvas.items.append(text("away", link={"kind": "slide", "cue": "d" * 32}))
    assert WIN.save_design_project()
    before = (old / "project.json").read_bytes()
    close_all()

    WIN.start_blank_slide()
    WIN.set_deck_size("portrait")
    WIN.slide_canvas.items.append(text("mine"))

    def first(dialog, names, tiles, add, every):
        assert [names.itemText(n) for n in range(names.count())] == ["Old"] and len(tiles.tiles) == 3 and not add.isEnabled()
        for number in (0, 2):
            tiles.tiles[number].click()
        assert add.isEnabled()
        add.click()
    in_window(first)
    assert [page["items"][0].get("text") for page in WIN.design_pages] == ["mine", "one", "three"] and WIN.design_index == 1
    came = WIN.design_pages[1]
    assert came["size"] == "portrait" and came["items"][0]["w"] < 400 and not came.get("no_master")
    assert came["items"][0]["link"]["cue"] == WIN.design_pages[2]["cue_id"] != cue, "the link leads to the slide that came along"
    assert "link" not in came["items"][1], "the slide it led to stayed behind"
    # a logo that stood on every slide there comes as an object of its own; ours is not put on them
    from app.slide_master import MASTER_KEY
    from app.window.deck_slides import fit_in
    logo = {**text("logo"), "from_master": True, "master_ref": "m", "locked": True}
    made = fit_in([{"background": QColor("#fff"), "items": [logo], MASTER_KEY: {"items": [logo]}}], [{"items": [], MASTER_KEY: {"items": []}}], None)[0]
    assert made["no_master"] and MASTER_KEY not in made and not {"from_master", "master_ref", "locked"} & set(made["items"][0])
    in_window(lambda dialog, names, tiles, add, every: (every.click(), add.isEnabled() or 1 / 0, dialog.reject()))
    assert len(WIN.design_pages) == 3 and (old / "project.json").read_bytes() == before

    # out of a presentation with a password, whose files are locked again afterwards
    vault.protect(old, "pass")
    vault.lock(old)
    asked = []
    WIN.unlock_presentation = lambda folder: asked.append(1) or (len(asked) > 1 and (not vault.needs_password(folder) or vault.unlock(folder, "pass") or True))

    def second(dialog, names, tiles, add, every):
        assert names.currentIndex() == -1 and not tiles.tiles and not asked, "nobody is asked for a password unasked"
        names.setCurrentIndex(0)
        assert names.currentIndex() == -1 and not tiles.tiles
        names.setCurrentIndex(0)
        tiles.tiles[1].click()
        add.click()
    in_window(second)
    del WIN.unlock_presentation
    path = Path(WIN.design_pages[2]["items"][0]["path"])
    assert old not in path.parents and vault.lock(old) and path.is_file()
    name_dialog.ask_presentation_name = lambda *k, **m: "New"
    assert WIN.save_design_project()
    assert len(json.loads((WIN.active_project_path / "project.json").read_text(encoding="utf-8"))["design_pages"]) == 4
    close_all()


def copied(**what):
    mime = QMimeData()
    if "words" in what:
        mime.setText(what["words"])
    if "image" in what:
        mime.setImageData(what["image"])
    if "files" in what:
        mime.setUrls([QUrl.fromLocalFile(str(one)) for one in what["files"]])
    return mime


class Clipboard:
    """The computer's own clipboard is left alone."""
    held = QMimeData()

    def mimeData(self):
        return self.held


def test_pasting_from_other_programs():
    WIN.start_blank_slide()
    canvas, board = WIN.slide_canvas, Clipboard()
    kept, QApplication.clipboard = QApplication.clipboard, staticmethod(lambda: board)
    try:
        assert not canvas.can_paste()
        board.held = copied(words="Volcanoes\r\nMagma rises.\r\n")
        canvas.note_copy()
        assert canvas.can_paste()
        canvas.paste_clipboard()
        assert canvas.items[-1]["text"] == "Volcanoes\nMagma rises." and canvas.selected == 0
        board.held = copied(words="word " * 900)
        canvas.paste_clipboard()
        item = canvas.items[-1]
        assert item["font"] < 28 and item["x"] >= 0 and item["x"] + item["w"] <= canvas.slide_w and item["y"] >= 0
        image = QImage(300, 200, QImage.Format.Format_ARGB32)
        image.fill(QColor("#336699"))
        board.held = copied(image=image)
        canvas.paste_clipboard()
        assert canvas.items[-1]["type"] == "image" and Path(canvas.items[-1]["path"]).parent.name == "pasted"
        board.held = copied(files=[picture(ROOT / "b.png")])
        canvas.paste_clipboard()
        assert canvas.items[-1]["path"].endswith("b.png") and len(canvas.items) == 4
        assert canvas.items[-1]["x"] >= 0 and canvas.items[-1]["y"] >= 0
        # what was copied on the slide afterwards is newer
        canvas.set_selection([0])
        canvas.copy_selected()
        canvas.paste_clipboard()
        assert canvas.items[-1]["text"].startswith("Volcanoes") and len(canvas.items) == 5
        # one word goes into the chosen cell of a table
        canvas.note_copy()
        board.held = copied(words="lava")
        WIN.add_canvas_table(3, 3)
        table = canvas.items[canvas.selected]
        assert table["type"] == "table"
        canvas.table_cell = (table, 1, 1)
        canvas.paste_clipboard()
        assert canvas.items[canvas.selected]["cells"][1][1] == "lava" and len(canvas.items) == 6
        board.held = copied(words=f"https://youtu.be/{SIGN}")
        got = []
        canvas.linkPasted.disconnect()
        canvas.linkPasted.connect(got.append)
        canvas.paste_clipboard()
        assert got == [f"https://youtu.be/{SIGN}"] and len(canvas.items) == 6
        canvas.linkPasted.connect(WIN.add_web_video)
        for _ in range(7):
            canvas.undo()
        assert not canvas.items
    finally:
        QApplication.clipboard = kept
    close_all()


def test_which_addresses_are_videos():
    for address, start in ((f"https://www.youtube.com/watch?v={SIGN}", 0), (f"youtu.be/{SIGN}?t=90", 90), (f"https://m.youtube.com/watch?t=1m30s&v={SIGN}", 90),
                           (f"https://www.youtube.com/shorts/{SIGN}", 0), (f"https://youtube.com/live/{SIGN}?si=x", 0), (f" https://youtu.be/{SIGN}\n", 0),
                           (f'<iframe width="1" src="https://www.youtube.com/embed/{SIGN}?start=7" allow="x"></iframe>', 7)):
        assert video_links.read(address) == (SIGN, start), address
    for address in ("", "hello", "https://example.com/watch?v=" + SIGN, "https://youtube.com.example.com/watch?v=" + SIGN, "https://www.youtube.com/",
                    "https://youtu.be/short", f"javascript:https://youtu.be/{SIGN}", f"see https://youtu.be/{SIGN}", "https://[bad", None):
        assert video_links.read(address) is None, address
    assert not video_links.valid({"video": '"><script>'}) and not video_links.valid({"video": 5}) and not video_links.valid(None)
    page = video_links.page({"video": SIGN, "start": "1&x=<"})
    assert f"/embed/{SIGN}?" in page and "start=0" in page
    assert video_links.page({"video": SIGN, "start": 1e999}) and "start=40" in video_links.page({"video": SIGN, "start": 40})


def test_a_video_on_the_slide():
    WIN.start_blank_slide()
    shot = QImage(480, 360, QImage.Format.Format_RGB32)
    shot.fill(QColor("#225588"))
    kept, answers = video_links.look_up, [OSError(), video_links.NotShared(), ("Bunny", shot)]

    def look_up(_sign):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer
    video_links.look_up = look_up
    seen = []

    def use(window):
        window.show()

        def press():
            window.add.click()
            for _ in range(100):
                QTest.qWait(10)
                if window.add.isEnabled() or window.answer:
                    return
        window.field.setText("https://example.com")
        press()
        window.field.setText(f"https://youtu.be/{SIGN}?t=12")
        for _ in range(3):
            seen.append(window.note.text())
            press()
        return window.answer is not None
    real, VideoLinkWindow.exec = VideoLinkWindow.exec, use
    try:
        WIN.add_web_video()
        item = WIN.slide_canvas.items[-1]
        assert "not the link" in seen[0] and "could not be reached" in seen[1] and "outside YouTube" in seen[2]
        assert item["web"]["video"] == SIGN and item["web"]["start"] == 12 and item["web"]["title"] == "Bunny" and item["poster"]
        assert 0 < item["x"] and item["x"] + item["w"] < WIN.slide_canvas.slide_w and abs(item["w"] / item["h"] - 16 / 9) < .02
        assert WIN.web_code_button.text() == "Change the video…" and WIN.context_title.text() == "YouTube video"
        ident, place = item["web"]["id"], (item["x"], item["w"])
        answers.extend([OSError(), OSError(), ("Other", None)])
        item["x"] += 5
        WIN.edit_web()
        assert item["web"]["title"] == "Other" and item["web"]["id"] == ident and item["x"] == place[0] + 5 and len(WIN.slide_canvas.items) == 1
        WIN.slide_canvas.undo()
        assert WIN.slide_canvas.items[0]["web"]["title"] == "Bunny"
    finally:
        VideoLinkWindow.exec, video_links.look_up = real, kept
    name_dialog.ask_presentation_name = lambda *k, **m: "Film"
    assert WIN.save_design_project()
    folder = WIN.active_project_path
    close_all()
    WIN.open_project(folder)
    assert WIN.slide_canvas.items[0]["web"]["video"] == SIGN
    # PowerPoint gets the picture, and a click there opens the video
    from pptx import Presentation
    from shine_export import write_presentation
    WIN.capture_design_page()
    write_presentation(str(ROOT / "f.pptx"), WIN.design_pages, WIN.export_item_png, WIN.export_shape_caption)
    shapes = Presentation(str(ROOT / "f.pptx")).slides[0].shapes
    assert any(SIGN in str(shape.click_action.hyperlink.address) for shape in shapes)
    close_all()


def test_the_video_runs_without_asking():
    from PySide6.QtCore import QRectF
    from PySide6.QtWidgets import QWidget
    from app.widgets import web_view
    ran = []

    class Box(QWidget):
        from PySide6.QtCore import Signal
        said, failed, ready, view = Signal(str), Signal(str), False, None
        play = lambda self, web, quiet=False: ran.append(web["video"])
        stop = lambda self: None
    kept, web_view.WebBox = web_view.WebBox, Box
    host = QWidget()
    host.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    host.resize(960, 540)
    host.show()
    try:
        stage = web_view.WebStage(host, lambda: QRectF(host.rect()), None, None, None, lambda: True)
        good = {**text(""), "web": video_links.web_part(SIGN, 0, "x")}
        stage.enter([good], (960, 540))
        assert ran == [SIGN] and stage.key is None
        stage.enter([{**text(""), "web": {"id": "z", "video": '"><script>', "title": "x"}}], (960, 540))
        assert ran == [SIGN] and stage.box is None and stage.key is None
        stage.close()
    finally:
        web_view.WebBox = kept
        host.close()
        host.deleteLater()           # as the show does: left to Python, it is taken apart in the middle of an event
        QTest.qWait(20)


def test_the_page_is_handed_out_on_this_computer_only():
    from PySide6.QtNetwork import QHostAddress, QTcpSocket
    host = video_links.host()
    address = QUrl(host.address(video_links.web_part(SIGN, 3, "x")))
    assert host.server.serverAddress() == QHostAddress(QHostAddress.SpecialAddress.LocalHost)

    def ask(path):
        line = QTcpSocket()
        line.connectToHost("127.0.0.1", address.port())
        line.write(f"GET {path} HTTP/1.1\r\nHost: x\r\n\r\n".encode())
        for _ in range(100):
            QTest.qWait(10)
            if line.state() == line.SocketState.UnconnectedState:
                break
        return bytes(line.readAll()).decode()
    assert SIGN in ask(address.path()) and "frame-src https://www.youtube-nocookie.com" in ask(address.path())
    assert ask("/").startswith("HTTP/1.1 404") and ask("/../settings.json").startswith("HTTP/1.1 404")


def test_every_language_has_the_words():
    source = Path(__file__).resolve().parents[1]
    keys = {line.split("\t")[0] for line in (source / "assets" / "ui_languages.tsv").read_text(encoding="utf-8-sig").splitlines()}
    used = {"YouTube video", "YouTube video…", "Change the video…", "This video needs the internet."}
    for file in ("window/deck_slides.py", "widgets/video_link_window.py"):
        words = (source / "app" / file).read_text(encoding="utf-8")
        used |= set(re.findall(r'(?:msg|say|tool_dialog)\("([^"]+)"', words)) | set(re.findall(r'(?:return|found,) "([A-Z][^"]+)"', words))
    assert not (missing := {word for word in used if word not in keys}), missing


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name, flush=True)
    sys.stdout.flush()
    os._exit(0)
