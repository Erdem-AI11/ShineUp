"""Version history: a version with every save, cheap, thinned out, looked at, copied and brought back."""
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
name_dialog.ask_presentation_name = lambda *k, **m: "History"
from app.window.main_window import StageOne                                # noqa: E402
import time                                                                # noqa: E402
from PySide6.QtWidgets import QDialog                                      # noqa: E402
from app import deck_history as H                                          # noqa: E402
from app.window import deck_history_window as W                            # noqa: E402


def deck(*words, picture="x" * 5000):
    return {"design_pages": [{"background": "#ffffff", "items": [{"type": "text", "text": word, "poster": picture}]} for word in words]}


def parts(folder):
    return sorted(path.name for path in (folder / "versions" / "parts").iterdir())


def test_kept_once_and_read_back():
    folder = ROOT / "one"
    folder.mkdir()
    first = H.keep(folder, deck("a", "b"), 1000)
    assert H.keep(folder, deck("a", "b"), 1001) is None and len(parts(folder)) == 3       # two slides and the picture they share
    H.keep(folder, deck("a", "c", "b"), 1002)
    assert len(parts(folder)) == 4
    found = H.versions(folder)
    assert [(one.at, one.count) for one in found] == [(1002, 3), (1000, 2)]
    assert H.load(first)["design_pages"] == deck("a", "b")["design_pages"]
    assert H.keep(folder, deck("back in time"), 5).at > 1002                              # the clock was set back
    (folder / "versions" / "parts" / parts(folder)[0]).write_bytes(b"broken")
    broken = 0
    for one in H.versions(folder):
        try:
            H.load(one)
        except ValueError:
            broken += 1
    assert broken


def test_thinned():
    folder, now = ROOT / "two", 1_800_000_000
    folder.mkdir()
    for number in range(50):
        H.keep(folder, deck(f"minute {number}"), now - 60 * (50 - number))
    for number in range(5):
        H.keep(ROOT / "two", deck("later"), now)
    H.thin(folder, now)
    left = H.versions(folder)
    assert 10 <= len(left) <= 13 and left[0].count == 1
    for one in left:
        H.load(one)
    assert len(parts(folder)) == len(left) + 1
    old = [type("V", (), {"at": now - day * 86400 - 5}) for day in range(400)]
    assert len(H.chosen(old, now)) == H.MOST and H.chosen(old, now)[:10] == old[:10]
    keep_room, H.ROOM = H.ROOM, 1
    H.thin(folder, now)
    H.ROOM = keep_room
    assert len(H.versions(folder)) == 1 and H.load(H.versions(folder)[0])


def test_a_long_presentation_does_not_slow_a_save():
    folder = ROOT / "three"
    folder.mkdir()
    pages = {"design_pages": [{"background": "#ffffff", "items": [{"type": "text", "text": f"{n} {k}", "x": k} for k in range(12)]} for n in range(1000)]}
    H.keep(folder, pages, 1)
    pages["design_pages"][500]["items"][0]["text"] = "new"
    began = time.perf_counter()
    H.saved(folder, {}, pages)
    took = time.perf_counter() - began
    assert len(H.versions(folder)) == 2 and took < 1.5, took


def test_locked_with_the_presentation():
    """Versions from before the password as well: nothing readable stays once the presentation is closed."""
    from app import vault
    folder = ROOT / "locked one"
    (folder / "slides").mkdir(parents=True)
    now = deck("SECRET WORD") | {"name": "locked one", "slides": []}
    (folder / "project.json").write_text(json.dumps(now), encoding="utf-8")
    H.saved(folder, deck("OLD SECRET"), now)
    vault.protect(folder, "right one")
    H.saved(folder, now, deck("NEW SECRET"))
    vault.sealed(folder)
    names = [path.name for path in (folder / "versions").rglob("*") if path.is_file()]
    assert len(H.versions(folder)) == 3
    assert vault.lock(folder)
    left = [path for path in folder.rglob("*") if path.is_file()]
    assert not H.versions(folder) and not [path for path in left if path.name in names]
    assert {path.relative_to(folder).parts[0] for path in left} <= {"project.json", vault.INDEX, vault.BLOBS}
    vault.unlock(folder, "right one")
    assert [H.load(one)["design_pages"][0]["items"][0]["text"] for one in H.versions(folder)] == ["NEW SECRET", "SECRET WORD", "OLD SECRET"]


window = StageOne(None)
window.recovery_dir = ROOT / "r"
window.start_blank_slide()


def test_in_the_editor():
    from app.account import pack_folder
    w = window
    c = w.slide_canvas
    c.items.append(c.text_item("first", 100, 100, 200, 50, 30))
    assert w.save_design_project()
    folder = w.active_project_path
    w.insert_design_page()
    c.items.append(c.text_item("second", 100, 100, 200, 50, 30))
    assert w.save_design_project() and w.save_design_project()
    assert [one.count for one in H.versions(folder)] == [2, 1]
    w.insert_design_page()                                                  # not saved yet
    answers = iter(((1, "copy"), (1, "restore")))

    def run(self):
        row, kind = next(answers)
        assert self.names.count() == 2 and "Today" in self.names.item(0).text()
        self.names.setCurrentRow(row)
        self.finish(kind)
        return 1
    real, QDialog.exec = QDialog.exec, run
    try:
        tab = w.workspace_tabs.currentIndex()
        w.open_deck_history()
        assert w.active_project_path is None and [i["text"] for i in w.design_pages[0]["items"]] == ["first"] and len(w.design_pages) == 1
        w.workspace_tabs.setCurrentIndex(tab)
        assert w.active_project_path == folder and len(w.design_pages) == 3
        w.open_deck_history()
    finally:
        QDialog.exec = real
    assert len(w.design_pages) == 1 and [one.count for one in H.versions(folder)] == [3, 2, 1]      # what was open is a version too
    assert w._tab_differs() and w.save_design_project() and H.versions(folder)[0].count == 1
    import io
    import zipfile
    assert not [name for name in zipfile.ZipFile(io.BytesIO(pack_folder(folder))).namelist() if name.startswith("versions")]


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name, flush=True)
    os._exit(0)
