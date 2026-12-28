"""A presentation with a password in the real windows: setting it, closing, opening, saving, drafts, the bin and backups."""
import faulthandler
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
core.SETTINGS_FILE.write_text(json.dumps({"language": "en", "theme_mode": "light", "animations_enabled": False, "confirm_close_tab": False}))

from PySide6.QtCore import Qt                                      # noqa: E402
from PySide6.QtTest import QTest                                           # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox                                 # noqa: E402

app = QApplication([])
faulthandler.dump_traceback_later(60, exit=True)
import app.widgets.name_dialog as name_dialog                              # noqa: E402
import app.widgets.notifications as notifications                          # noqa: E402
notifications.store().save = lambda: None
name_dialog.ask_presentation_name = lambda *k, **m: "Exam"
from app import vault                                                      # noqa: E402
from app.account import pack_folder, unpack_into                           # noqa: E402
from app.widgets.password_window import PasswordWindow                     # noqa: E402
from app.window.main_window import StageOne                                # noqa: E402

SECRET = "Question seventeen"
typed = {}


def answer(self):
    typed["asked"] = typed.get("asked", 0) + 1
    for word in typed["words"]:
        for field in self.fields:
            field.setText(word)
        self.go()
        if self.result():
            return 1
        typed["said"] = self.said.text()
    return 0


PasswordWindow.exec = answer


def told(*words, **_):
    raise AssertionError(f"a message came up: {words[1:]}")


for name in ("warning", "critical", "information"):
    setattr(QMessageBox, name, staticmethod(told))


def disk(folder):
    return b"".join(p.read_bytes() for p in folder.rglob("*") if p.is_file())


def test_whole():
    window = StageOne(None)
    window.recovery_dir = ROOT / "r"
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    window.show()
    window.settings["confirm_close_tab"] = False
    QTest.qWait(300)
    window.start_blank_slide()
    QTest.qWait(200)
    window.slide_canvas.add_text(SECRET, 100, 100, 400, 80, 30)
    typed["words"] = ["pass 1"]
    window.edit_password()                                       # never saved: it is saved first
    folder = window.active_project_path
    assert folder and vault.is_protected(folder) and SECRET.encode() in disk(folder)

    # A backup made while it is open carries nothing readable.
    packed = pack_folder(folder)
    copy = unpack_into(packed, core.PROJECTS_DIR, "Copy")
    assert SECRET.encode() not in disk(copy) and vault.needs_password(copy)

    # Closing the tab locks it, and nothing stays in memory for "reopen closed tab".
    window.close_workspace_tab(window._project_tab_index(folder))
    window.lock_closed_presentations()
    assert vault.is_open(folder)                                 # not in the first seconds
    window._unlocked_at.clear()
    window.lock_closed_presentations()
    assert vault.needs_password(folder) and SECRET.encode() not in disk(folder)
    assert str(folder.resolve()) not in window._project_tab_states
    assert all("design_pages" not in state for _, state in window._closed_project_tabs)
    window.refresh_recent_activity()
    window.refresh_live_project_list()

    # A wrong password opens nothing; then the right one.
    typed.update(words=["wrong"], asked=0)
    window.open_project(folder, _animate=False)
    assert typed["asked"] == 1 and typed["said"] and window._project_tab_index(folder) < 0 and vault.needs_password(folder)
    window.reopen_last_workspace_tab()
    assert window._project_tab_index(folder) < 0
    typed.update(words=["wrong", "pass 1"])
    window.open_project(folder, _animate=False)
    assert window._project_tab_index(folder) > 0 and window.slide_canvas.items[0]["text"] == SECRET

    # Changes: an unsaved draft on the disk is sealed, a save goes into the encrypted copy.
    window.slide_canvas.add_text("Second " + SECRET, 100, 300, 400, 80, 30)
    window.pages.setCurrentWidget(window.create_page)
    window.save_recovery_copy()
    draft = next((ROOT / "r").glob("*.json"))
    assert SECRET not in draft.read_text(encoding="utf-8") and "sealed" in draft.read_text(encoding="utf-8")

    # It crashed: the next start leaves nothing readable, and the draft comes back with the password.
    kept = draft.read_bytes()
    vault.KEYS.clear()
    vault.sweep(core.PROJECTS_DIR)
    assert SECRET.encode() not in disk(folder)
    window.recovery_paths.clear()
    window.recovery_last.clear()
    index = window._project_tab_index(folder)
    window._tab_switching = True
    window.workspace_tabs.removeTab(index)
    window._tab_switching = False
    window._forget_presentation(str(folder.resolve()))
    draft.write_bytes(kept)
    window.ask_recover_draft = lambda *k: "recover"
    typed.update(words=["pass 1"], asked=0)
    window.recover_drafts()
    assert typed["asked"] == 1 and [i["text"] for i in window.slide_canvas.items] == [SECRET, "Second " + SECRET]
    window._save_active_project_tab_state()
    assert window._tab_is_dirty(str(folder.resolve()))
    assert window.save_design_project()
    assert not (folder / vault.PENDING).exists()

    # Another password, then none.
    typed["words"] = ["pass 2"]
    window.edit_password()
    window.close_workspace_tab(window._project_tab_index(folder))
    window._unlocked_at.clear()
    window.lock_closed_presentations()
    typed["words"] = ["pass 1"]
    assert not window.unlock_presentation(folder)
    typed["words"] = ["pass 2"]
    window.open_project(folder, _animate=False)
    assert len(window.slide_canvas.items) == 2
    window.remove_password(folder)
    assert not vault.is_protected(folder) and window.save_design_project() and SECRET.encode() in disk(folder)

    # To the bin while it is open: only the encrypted files go there.
    window.edit_password()
    window.trash_project(folder)
    binned = next(window.trash_root().rglob(vault.INDEX)).parent
    assert SECRET.encode() not in disk(binned) and not vault.KEYS

    # The end of the program locks what is still open.
    typed["words"] = ["pass 1"]
    window.open_project(copy, _animate=False)
    assert SECRET.encode() in disk(copy)
    window.lock_closed_presentations(True)
    assert SECRET.encode() not in disk(copy)


for name, test in list(globals().items()):
    if name.startswith("test_"):
        test()
        print("ok", name, flush=True)
os._exit(0)
