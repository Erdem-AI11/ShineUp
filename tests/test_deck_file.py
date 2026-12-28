"""A presentation as one file (.shineup): whole on another computer, never over an existing one, and safe to open from anybody."""
import faulthandler
import json
import os
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "windows")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app.core as core                                                    # noqa: E402

ROOT = Path(tempfile.mkdtemp())
core.PROJECTS_DIR, core.USER_DATA_DIR, core.SETTINGS_FILE = ROOT / "p", ROOT, ROOT / "s.json"
core.MEDIA_DIR = ROOT / "assets" / "media"
core.PROJECTS_DIR.mkdir()
core.SETTINGS_FILE.write_text(json.dumps({"language": "en", "theme_mode": "light", "animations_enabled": False, "confirm_close_tab": False}))

from PySide6.QtCore import QMimeData, Qt, QUrl                             # noqa: E402
from PySide6.QtGui import QColor, QImage                                   # noqa: E402
from PySide6.QtTest import QTest                                           # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox       # noqa: E402

app = QApplication([])
faulthandler.dump_traceback_later(100, exit=True)
import app.widgets.name_dialog as name_dialog                              # noqa: E402
import app.widgets.notifications as notifications                          # noqa: E402
notifications.store().save = lambda: None
name_dialog.ask_presentation_name = lambda *k, **m: "Volcanoes"
from app import deck_file, vault                                           # noqa: E402
from app.widgets.password_window import PasswordWindow                     # noqa: E402
from app.window.main_window import StageOne                                # noqa: E402

said = []
for kind in ("warning", "critical", "information"):
    setattr(QMessageBox, kind, staticmethod(lambda *words, **_: said.append(str(words[2]))))
QMessageBox.exec = lambda self: 0
OUT = ROOT / "out"
OUT.mkdir()


def answer(self):
    for field in self.fields:
        field.setText("lava")
    self.go()
    return int(bool(self.result()))


PasswordWindow.exec = answer


def window():
    made = StageOne(None)
    made.recovery_dir = ROOT / "r"
    made.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    made.resize(1300, 800)
    made.show()
    QTest.qWait(100)
    return made


WIN = window()


def picture(name, colour):
    path = ROOT / name
    image = QImage(300, 200, QImage.Format.Format_RGB32)
    image.fill(QColor(colour))
    assert image.save(str(path))
    return path


def deck(tag):
    """A saved presentation with a picture and music from somewhere else on the computer."""
    WIN.start_blank_slide()
    assert WIN.slide_canvas.add_image(str(picture(f"{tag}.png", "#c03020")))
    WIN.remember_design_page()
    song = ROOT / f"{tag}.mp3"
    song.write_bytes(b"ID3" + tag.encode() * 500)
    WIN.design_pages[0]["slide_audio"] = {"name": song.name, "path": str(song)}
    WIN.design_pages[0]["speaker_notes"] = "Say hello"
    assert WIN.save_design_project()
    return WIN.active_project_path


def export(folder, name):
    QFileDialog.getSaveFileName = staticmethod(lambda *_k, **_m: (str(OUT / name), ""))
    WIN.export_shineup(folder)
    path = OUT / (name if name.endswith(".shineup") else name + ".shineup")
    assert path.is_file() and not list(OUT.glob("*.part")), said
    return path


def elsewhere(call):
    """The same as on another computer: nothing there knows these presentations."""
    kept, there = WIN.projects_dir, Path(tempfile.mkdtemp())
    WIN.projects_dir = there
    try:
        return call(there)
    finally:
        WIN.projects_dir = kept


def close_all():
    for index in range(WIN.workspace_tabs.count() - 1, 0, -1):
        WIN.saved_signatures.clear()
        WIN.close_workspace_tab(index)


def test_whole_on_another_computer():
    folder = deck("one")
    (ROOT / "one.png").unlink()                  # the file it came from is gone: the presentation has its own
    (ROOT / "one.mp3").unlink()
    assert WIN.save_design_project() and not said, said
    (folder / "media" / ("a" * 64 + ".png")).write_bytes(b"taken off long ago")
    path = export(None, "one")

    def there(projects):
        WIN.open_picture_file(str(path))
        assert not said, said
        new = WIN.active_project_path
        assert new.parent == projects and new.name == "Volcanoes"
        item = WIN.slide_canvas.items[-1]
        assert Path(item["path"]).parent == new / "media" and Path(item["path"]).is_file() and item["media_name"] == "one"
        audio = Path(WIN.design_pages[0]["slide_audio"]["path"])
        assert audio.is_file() and new in audio.parents
        assert WIN.design_pages[0]["speaker_notes"] == "Say hello"
        assert len(list((new / "media").iterdir())) == 1 and not (new / "versions").exists()
        assert not any((projects / deck_file.HOLD).iterdir())
        assert not WIN._tab_is_dirty(str(WIN._active_workspace_tab_data))
        close_all()
    elsewhere(there)


def test_never_over_the_one_here():
    folder = deck("two")
    path = export(None, "two.shineup")
    before = (folder / "project.json").read_bytes()
    count = lambda: sum((one / "project.json").is_file() for one in WIN.projects_dir.iterdir())      # noqa: E731
    asked, had = [], count()
    WIN.ask_same_presentation = lambda name: asked.append(name) or choice
    choice = ""
    WIN.open_picture_file(str(path))
    choice = "open"
    WIN.open_picture_file(str(path))
    assert count() == had and WIN.active_project_path == folder
    choice = "copy"
    WIN.open_picture_file(str(path))
    assert count() == had + 1 and WIN.active_project_path != folder and len(asked) == 3
    assert WIN._project_manifest(WIN.active_project_path)["name"] != WIN._project_manifest(folder)["name"]
    assert (folder / "project.json").read_bytes() == before
    del WIN.ask_same_presentation
    close_all()


def test_password_stays():
    folder = deck("three")
    vault.protect(folder, "lava")
    path = export(None, "three")
    with zipfile.ZipFile(path) as archive:
        assert not any(name.startswith(("slides/", "media/", "audio/")) for name in archive.namelist())
        assert all(b"Say hello" not in archive.read(name) for name in archive.namelist())

    def there(projects):
        WIN.open_picture_file(str(path))
        new = WIN.active_project_path
        assert new.parent == projects and vault.is_protected(new), said
        assert WIN.design_pages[0]["speaker_notes"] == "Say hello" and Path(WIN.slide_canvas.items[-1]["path"]).is_file()
        assert not deck_file.mark_of(new).get("unread")
        close_all()
        assert vault.lock(new)
    elsewhere(there)
    close_all()


def forged(name, change=None, note=None, extra=(), manifest=None):
    source, path = export(SAFE, "safe"), OUT / name
    with zipfile.ZipFile(source) as old, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as new:
        for one in old.namelist():
            data = old.read(one)
            if one == deck_file.NOTE and note is not None:
                data = json.dumps({**json.loads(data), **note}).encode()
            if one == "project.json" and change is not None:
                held = json.loads(data)
                change(held)
                data = json.dumps(held).encode()
            if one == "project.json" and manifest is not None:
                data = manifest
            new.writestr(one, data)
        for one, data in extra:
            new.writestr(one, data)
    return path


def test_files_from_anybody():
    global SAFE
    SAFE = deck("four")
    close_all()
    refused = {
        "outside": forged("a.shineup", extra=[("../evil.txt", b"x")]),
        "deep": forged("b.shineup", extra=[("media/../../evil.txt", b"x")]),
        "drive": forged("c.shineup", extra=[("C:/evil.txt", b"x")]),
        "device": forged("d.shineup", extra=[("media/con.png", b"x")]),
        "twice": forged("e.shineup", extra=[("media/A.png", b"x"), ("media/a.png", b"y")]),
        "bomb": forged("f.shineup", extra=[("media/big.bin", bytes(180 * 2 ** 20))]),
        "words": forged("g.shineup", manifest=b"{not json"),
        "list": forged("h.shineup", manifest=b"[1, 2]"),
        "nested": forged("i.shineup", manifest=b"[" * 200000),
        "items": forged("j.shineup", lambda held: held["design_pages"][0].update(items=[{"type": "image", "x": "left"}])),
    }
    whole = export(SAFE, "safe").read_bytes()
    (OUT / "k.shineup").write_bytes(whole[:len(whole) // 2])
    (OUT / "l.shineup").write_bytes(b"")
    spoiled = bytearray(whole)
    spoiled[len(spoiled) // 3] ^= 255
    (OUT / "m.shineup").write_bytes(spoiled)
    (OUT / "n.shineup").write_bytes(b"MZ" + bytes(5000))
    refused.update(half=OUT / "k.shineup", empty=OUT / "l.shineup", spoiled=OUT / "m.shineup", other=OUT / "n.shineup")

    def there(projects):
        for what, path in refused.items():
            said.clear()
            WIN.open_picture_file(str(path))
            assert said == ["This file is damaged or is not a Shine Up presentation."], (what, said)
            left = [one for one in projects.rglob("*") if one.name != deck_file.HOLD]
            assert not left, (what, left)
        said.clear()
        WIN.open_picture_file(str(forged("newer.shineup", note={"format": deck_file.FORMAT + 1})))
        assert "newer version" in said[0]
        said.clear()
        usage = shutil.disk_usage
        shutil.disk_usage = lambda _place: type("U", (), {"free": 1000})
        try:
            WIN.open_picture_file(str(OUT / "safe.shineup"))
        finally:
            shutil.disk_usage = usage
        assert "not enough room" in said.pop()
    elsewhere(there)
    assert not list(ROOT.rglob("evil.txt"))


def test_points_nowhere_else():
    def change(held):
        page = held["design_pages"][0]
        page["items"][0]["path"] = r"\\server\share\x.png"
        page["items"].append({"type": "table", "x": 0, "y": 0, "w": 9, "h": 9, "source": {"path": "C:/secret.xlsx", "cells": []}})
        page["slide_audio"] = {"name": "x", "path": "//server/share/x.mp3"}
        held["presentation_playlist"] = [{"path": "C:/x.mp3"}]
        held["slides"] = ["../../x.png", r"\\server\x.png", *held["slides"]]
    path = forged("points.shineup", change)
    projects = Path(tempfile.mkdtemp())
    hold = deck_file.unpack(path, projects)
    text = (hold / "project.json").read_text(encoding="utf-8")
    assert "server" not in text and "secret" not in text and "x.mp3" not in text and "../" not in text
    folder = deck_file.settle(hold, projects, "CON", "0" * 32)
    assert folder.name == "_CON" and (folder / "project.json").is_file()


def test_stopping_leaves_nothing():
    projects = Path(tempfile.mkdtemp())
    path = export(SAFE, "stop")
    for work in (lambda: deck_file.unpack(path, projects, lambda: True), lambda: deck_file.pack(SAFE, OUT / "never.shineup", lambda: True)):
        try:
            work()
            raise AssertionError("went on")
        except deck_file.Stopped:
            pass
    assert not any((projects / deck_file.HOLD).iterdir()) and not list(OUT.glob("never*"))


def test_dropping_and_windows():
    from app import file_types
    path = export(SAFE, "drop")
    opened = []
    WIN.open_picture_file, kept = opened.append, WIN.open_picture_file
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(path)), QUrl.fromLocalFile(str(ROOT / "four.png"))])
    WIN.open_dropped_presentations(WIN.dropped_presentations(mime))
    WIN.import_dropped_media([str(path)], WIN.slide_canvas.rect().center())
    QTest.qWait(50)
    WIN.open_picture_file = kept
    assert [Path(one) for one in opened] == [path, path]
    values = file_types.wanted_values()
    assert (".shineup", "", "ShineUp.Deck") in values and not any(key in (".pptx", ".pdf", ".png") for key, _n, _d in values)
    assert file_types.opened_files([str(path)]) == [str(path.resolve())]
    root = Path(__file__).resolve().parents[1]
    assert ".shineup" in (root / "installer" / "msix" / "AppxManifest.xml").read_text(encoding="utf-8")


def test_every_language_has_the_words():
    from app.core import APP_DIR
    keys = {line.split("\t")[0] for line in (APP_DIR / "assets" / "ui_languages.tsv").read_text(encoding="utf-8-sig").splitlines()}
    assert {"Export as Shine Up file", "Add as a copy", "Open the one here", "“{0}” is already on this computer.",
            "This file was made with a newer version of Shine Up. Update Shine Up to open it.",
            "This file is damaged or is not a Shine Up presentation.",
            "There is not enough room on the disk for this presentation."} <= keys


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name, flush=True)
    sys.stdout.flush()
    os._exit(0)
