"""Presentations are not lost: a damaged file comes back from its versions, copies, and a backup in a folder of one's own."""
import faulthandler
import json
import os
import shutil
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

from PySide6.QtCore import Qt                                              # noqa: E402
from PySide6.QtGui import QColor                                           # noqa: E402
from PySide6.QtTest import QTest                                           # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox       # noqa: E402

app = QApplication([])
faulthandler.dump_traceback_later(100, exit=True)
import app.widgets.name_dialog as name_dialog                              # noqa: E402
import app.widgets.notifications as notifications                          # noqa: E402
notifications.store().save = lambda: None
from app import deck_backup, deck_file, vault                              # noqa: E402
from app.window.deck_care import DAMAGED                                   # noqa: E402
from app.window.main_window import StageOne                                # noqa: E402

said, press = [], [None]
for kind in ("warning", "critical", "information"):
    setattr(QMessageBox, kind, staticmethod(lambda *words, **_: said.append(str(words[2]))))


def answer(box):
    said.append(box.text() + " " + box.informativeText())
    chosen = next((b for b in box.buttons() if b.text() == press[0]), None)
    box.clickedButton = lambda: chosen
    return 0


QMessageBox.exec = answer
WIN = StageOne(None)
WIN.recovery_dir = ROOT / "r"
WIN.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
WIN.resize(1300, 800)
WIN.show()


def deck(name, words="Magma"):
    name_dialog.ask_presentation_name = lambda *k, **m: name
    WIN.start_blank_slide()
    WIN.slide_canvas.items.append({"type": "text", "text": words, "x": 40, "y": 40, "w": 400, "h": 80, "font": 36,
                                   "color": QColor("#202020"), "opacity": 100})
    assert WIN.save_design_project()
    return WIN.active_project_path


def close_all():
    for index in range(WIN.workspace_tabs.count() - 1, 0, -1):
        WIN.saved_signatures.clear()
        WIN.close_workspace_tab(index)
    WIN.active_project_path = None


def words_of(folder):
    manifest = json.loads((folder / "project.json").read_text(encoding="utf-8"))
    return [item.get("text") for page in manifest["design_pages"] for item in page["items"]]


def count():
    return sum((one / "project.json").is_file() for one in WIN.projects_dir.iterdir())


def test_a_damaged_file_comes_back():
    folder = deck("Volcanoes")
    close_all()
    whole = (folder / "project.json").read_bytes()
    for spoiled in (whole[:len(whole) // 2], bytes(len(whole)), b"[]", b'{"design_pages": 5}'):
        (folder / "project.json").write_bytes(spoiled)
        said.clear()
        press[0] = "Cancel"
        WIN.open_project(folder)
        assert (folder / "project.json").read_bytes() == spoiled, "written over"
        assert "damaged" in said[0] and "1 slides" in said[0] and WIN._project_tab_index(folder) < 0
        press[0] = "Restore version"
        WIN.open_project(folder)
        assert words_of(folder) == ["Magma"] and WIN.active_project_path == folder
        assert WIN.slide_canvas.items[0]["text"] == "Magma" and (folder / DAMAGED).read_bytes() == spoiled
        assert WIN.save_design_project()
        close_all()
    (folder / "project.json").write_bytes(whole[:len(whole) // 2])
    WIN.open_project(folder)
    assert WIN._project_manifest(folder)["name"] == "Volcanoes"
    close_all()
    # with no version there is nothing to offer, and nothing is touched
    shutil.rmtree(folder / "versions")
    (folder / "project.json").write_bytes(b"\0" * 50)
    said.clear()
    WIN.open_project(folder)
    assert said == ["The file of this presentation is damaged and cannot be opened."]
    assert (folder / "project.json").read_bytes() == b"\0" * 50
    WIN.active_project_path = folder
    WIN.save_active_project()
    assert (folder / "project.json").read_bytes() == b"\0" * 50
    WIN.active_project_path = None
    shutil.rmtree(folder)


def test_a_copy_from_the_list():
    folder = deck("Rivers", "Nile")
    WIN.slide_canvas.items[0]["text"] = "Amazon"       # changed and not saved: the copy has it
    WIN.duplicate_presentation(folder)
    new = folder.with_name("Rivers (2)")
    assert words_of(new) == ["Amazon"] and WIN._project_manifest(new)["name"] == "Rivers (2)"
    assert deck_file.mark_of(new).get("id") != deck_file.mark_of(folder).get("id")
    vault.protect(folder, "nile")
    close_all()
    assert vault.lock(folder)
    WIN.duplicate_presentation(folder)
    third = folder.with_name("Rivers (3)")
    assert vault.needs_password(third) and b"Amazon" not in b"".join(p.read_bytes() for p in third.rglob("*") if p.is_file())
    vault.unlock(third, "nile")
    assert words_of(third) == ["Amazon"]
    vault.lock(third)


def wait_for_backup():
    for _ in range(400):
        QTest.qWait(20)
        if not WIN._backup_busy:
            return
    raise AssertionError("the backup did not end")


def test_backup_and_back():
    stick = ROOT / "stick"
    stick.mkdir()
    (stick / "Shine Up").mkdir()
    (stick / "Shine Up" / "Rivers.shineup").write_bytes(b"another computer's")
    QFileDialog.getExistingDirectory = staticmethod(lambda *_k: str(stick))
    said.clear()
    assert WIN.choose_backup_folder()
    wait_for_backup()
    place = stick / "Shine Up"
    assert not said and len(list(place.glob("*.shineup"))) == count() + 1, said
    assert (place / "Rivers.shineup").read_bytes() == b"another computer's"
    assert WIN.settings["backup_last"]["count"] == count()
    assert json.loads(core.SETTINGS_FILE.read_text())["backup_folder"] == str(place)
    # only what changed is written again
    before = {one.name: one.stat().st_mtime_ns for one in place.glob("*.shineup")}
    folder = deck("Lakes", "Van")
    assert WIN._deck_backup_timer.isActive(), "a save is followed by a backup"
    WIN.back_up_presentations(False)
    wait_for_backup()
    after = {one.name: one.stat().st_mtime_ns for one in place.glob("*.shineup")}
    assert set(after) - set(before) == {"Lakes.shineup"} and all(after[name] == before[name] for name in before)
    # a damaged one never replaces its good copy
    whole = (folder / "project.json").read_bytes()
    (folder / "project.json").write_bytes(whole[:60])
    assert deck_backup.run(WIN.projects_dir, place, WIN.settings["backup_id"])[1] == 1
    assert (place / "Lakes.shineup").stat().st_mtime_ns == after["Lakes.shineup"] and not list(place.glob("*.new"))
    (folder / "project.json").write_bytes(whole)
    # the stick is out
    stick.rename(ROOT / "away")
    WIN.back_up_presentations(True)
    assert "not here now" in said.pop()
    WIN.refresh_backup_settings()
    assert "not here" in WIN.backup_time_note.text()
    # another computer, with nothing on it
    close_all()
    kept, had = WIN.projects_dir, count()
    WIN.projects_dir = ROOT / "p2"
    WIN.projects_dir.mkdir()
    QFileDialog.getExistingDirectory = staticmethod(lambda *_k: str(ROOT / "away"))
    WIN.restore_backup()
    assert count() == had and f"{had} presentations came back." in said[-1] and "1 files" in said[-1], said
    assert words_of(WIN.projects_dir / "Lakes") == ["Van"]
    WIN.restore_backup()
    assert count() == had and "nothing there" in said[-1]
    WIN.projects_dir = kept


def test_a_stick_with_another_letter():
    place, ident = deck_backup.prepare(ROOT / "f")
    kept = deck_backup._sticks
    deck_backup._sticks = lambda: [Path("Q:\\"), Path(place.anchor)]
    try:
        assert deck_backup.find("Z:\\" + str(place.relative_to(place.anchor)), ident) == place
        assert deck_backup.find("Z:\\nothing", ident) is None
    finally:
        deck_backup._sticks = kept
    list(deck_backup._sticks())


def test_every_language_has_the_words():
    import re
    source = Path(__file__).resolve().parents[1]
    keys = {line.split("\t")[0] for line in (source / "assets" / "ui_languages.tsv").read_text(encoding="utf-8-sig").splitlines()}
    for file in ("deck_care.py", "deck_backups.py", "deck_files.py"):
        text = (source / "app" / "window" / file).read_text(encoding="utf-8")
        used = set(re.findall(r'(?:msg|row|button)\((?:group, )?"([^"]+)"', text)) | set(re.findall(r'row\(group, "[^"]+", "([^"]+)"', text))
        used |= set(re.findall(r'problem = "([^"]+)"', text))
        missing = {word for word in used if word not in keys}
        assert not missing, missing


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name, flush=True)
    sys.stdout.flush()
    os._exit(0)
