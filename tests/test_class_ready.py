"""What must not go wrong before a class: an update on a slow line or during a show, F5 that starts the show, a screen that stays on."""
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "windows")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import apart  # noqa: E402,F401  (first: keeps the user's own files out of it)
import app.core as core                                                    # noqa: E402

ROOT = Path(tempfile.mkdtemp())
core.PROJECTS_DIR, core.USER_DATA_DIR, core.SETTINGS_FILE = ROOT / "p", ROOT, ROOT / "s.json"
core.MEDIA_DIR = ROOT / "assets" / "media"
core.PROJECTS_DIR.mkdir()
core.SETTINGS_FILE.write_text(json.dumps({"language": "en", "theme_mode": "light", "animations_enabled": False, "confirm_close_tab": False}))

from PySide6.QtCore import QObject, Qt, QTimer, Signal                     # noqa: E402
from PySide6.QtTest import QTest                                           # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget                        # noqa: E402

app = QApplication([])
import app.widgets.name_dialog as name_dialog                              # noqa: E402
import app.widgets.notifications as notifications                          # noqa: E402
notifications.store().save = lambda: None
name_dialog.ask_presentation_name = lambda *k, **m: "Lesson"
import updater                                                             # noqa: E402
from app import awake, startup_update                                      # noqa: E402
from app.widgets.common import StartupSplash                               # noqa: E402

RELEASE = (1, "v3000.3.0", {"size": 10 ** 8, "name": "x.exe"}, "notes")


class FakeJob(QObject):
    result, failed, progress, finished = Signal(object), Signal(str), Signal(int), Signal()
    comes = False                                # whether the download ends

    def __init__(self, asset=None, parent=None):
        super().__init__(parent)
        self.asset = asset

    def start(self):
        if self.asset is None:
            QTimer.singleShot(0, lambda: self.result.emit(RELEASE))
        elif self.comes:
            QTimer.singleShot(0, lambda: self.result.emit(Path("new.exe")))


def card():
    StartupSplash._test_settings = {"theme_mode": "light"}
    splash = StartupSplash(app.primaryScreen())
    splash.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    splash.show()
    return splash


def try_update(comes):
    """update_first() as in the installed app. Returns whether it closes, what ran, and the card."""
    ran, splash = [], card()
    kept = updater.UpdateJob, updater.run_installer, updater.cached_installer, startup_update.SLOW_MS
    updater.UpdateJob, updater.run_installer, updater.cached_installer = FakeJob, ran.append, lambda _asset: None
    FakeJob.comes, startup_update.HOLD_MS, startup_update.SLOW_MS, startup_update.outcome = comes, 200, 400, None
    sys.frozen = True
    try:
        closes = startup_update.update_first(splash)
    finally:
        del sys.frozen
        updater.UpdateJob, updater.run_installer, updater.cached_installer, startup_update.SLOW_MS = kept
    splash.hide()
    return closes, ran, splash


def test_an_update_comes_in_by_itself():
    closes, ran, splash = try_update(True)
    assert closes and ran and not hasattr(splash, "offer_later"), "there is no key to put it off"


def test_a_slow_line_does_not_hold_up_a_class():
    closes, ran, splash = try_update(False)
    assert not closes and not ran and splash.coming is None
    assert startup_update.outcome == (RELEASE[1], RELEASE[3], RELEASE[2]), "it is said in the window"


class Loads(QObject):
    """A download that waits for the test."""
    result, failed, progress, finished = Signal(object), Signal(str), Signal(int), Signal()
    made = []

    def __init__(self, asset=None, parent=None):
        super().__init__()
        self.asset, self.on, self.stopped = asset, False, False
        self.made.append(self)

    def start(self):
        self.on = True

    def isRunning(self):
        return self.on

    def requestInterruption(self):
        self.stopped = True

    def wait(self, *_):
        self.on = False


def test_an_update_found_while_shine_up_is_open():
    asset = {**RELEASE[2], "digest": "sha256:" + "a" * 64}
    owner, said, asked, showing = QWidget(), [], [], [False]
    owner.settings = {}
    owner.notify_update = lambda *what: said.append(what)
    kept = updater.UpdateJob, updater.cached_installer
    ready = [None]
    updater.UpdateJob, updater.cached_installer = Loads, lambda _asset: ready[0]
    sys.frozen = True
    try:
        control = updater.UpdateController(owner, lambda key: key, lambda: None, lambda: showing[0])
        control.offer_install = lambda ask=True: asked.append(control.installer)
        release = (RELEASE[0], RELEASE[1], asset, RELEASE[3])
        showing[0] = True
        control.offer_download(release, False)
        assert not said and not Loads.made, "nothing during a show"
        showing[0] = False
        control.offer_download(release, False)
        control.offer_download(release, False)
        assert len(Loads.made) == 1 and Loads.made[0].on and not asked, "it comes in quietly, once"
        # "Update now" shows the download that is running instead of beginning again.
        control.start_download(asset)
        assert len(Loads.made) == 1 and control.job is Loads.made[0] and control.progress_dialog is not None
        showing[0] = True
        Loads.made[0].result.emit(Path("new.exe"))
        assert not asked, "a show has begun meanwhile: nothing opens over it"
        Loads.made[0].on = False
        Loads.made[0].finished.emit()
        assert control.job is None and control.quiet is None
        # It is there already: no second download.
        showing[0], ready[0] = False, Path("new.exe")
        control.start_download(asset)
        assert len(Loads.made) == 1 and asked == [Path("new.exe")]
    finally:
        del sys.frozen
        updater.UpdateJob, updater.cached_installer = kept


def test_the_update_page_has_one_key():
    from PySide6.QtWidgets import QPushButton
    page = updater.UpdatePage(None, lambda key: key, "v9000.0.0", "")
    assert [button.text() for button in page.findChildren(QPushButton)] == ["Update now"]


def test_f5_starts_the_show():
    from app.window.main_window import StageOne
    window = StageOne(None)
    window.recovery_dir = ROOT / "r"
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    window.show()
    window.start_blank_slide()
    window.insert_design_page()
    window.insert_design_page()
    shown = []
    window.run_solo_show = lambda pages, start=0, *_k, **_m: shown.append((len(pages), start))
    window.present_home_project = lambda folder: shown.append(folder.name)
    screens = 1
    import app.window.editor_deck as deck
    deck.QGuiApplication = type("G", (), {"screens": staticmethod(lambda: [None] * screens)})
    keys = {shortcut.key().toString(): shortcut for shortcut in window.shortcuts}
    keys["F5"].activated.emit()
    keys["Shift+F5"].activated.emit()
    window.preview_button.click()
    assert shown == [(3, 0), (3, 2), (3, 2)], shown
    screens = 2
    keys["F5"].activated.emit()
    assert shown[-1] == "Lesson" and not window._tab_is_dirty(str(window._active_workspace_tab_data))
    window.open_workspace_home()
    QTest.qWait(50)
    keys["F5"].activated.emit()
    assert len(shown) == 4 and window.pages.currentWidget() is window.projects_page, (shown, window.pages.currentWidget().objectName())
    # the screen stays on in Live Control only
    calls, kept = [], awake.stay_on
    awake.stay_on = lambda: calls.append(1)
    awake.look()
    assert not calls and app._awake_timer.isActive() and awake.EVERY < 60000
    window.pages.setCurrentWidget(window.live_page)
    awake.look()
    awake.stay_on = kept
    assert calls == [1]
    awake.stay_on()


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name, flush=True)
    sys.stdout.flush()
    os._exit(0)
