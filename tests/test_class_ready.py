"""What must not go wrong before a class: an update that can be put off, F5 that starts the show, a screen that stays on."""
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

from PySide6.QtCore import QObject, QPointF, Qt, QTimer, Signal            # noqa: E402
from PySide6.QtTest import QTest                                           # noqa: E402
from PySide6.QtWidgets import QApplication                                 # noqa: E402

app = QApplication([])
import app.widgets.name_dialog as name_dialog                              # noqa: E402
import app.widgets.notifications as notifications                          # noqa: E402
notifications.store().save = lambda: None
name_dialog.ask_presentation_name = lambda *k, **m: "Lesson"
import updater                                                             # noqa: E402
from app import awake, startup_update                                      # noqa: E402
from app.widgets.common import StartupSplash                               # noqa: E402

RELEASE = (1, "v3000.1.0", {"size": 10 ** 8, "name": "x.exe"}, "notes")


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


def try_update(comes, later):
    """update_first() as in the installed app; `later`: the key on the card is pressed."""
    ran, splash = [], card()
    kept = updater.UpdateJob, updater.run_installer, updater.cached_installer
    updater.UpdateJob, updater.run_installer, updater.cached_installer = FakeJob, ran.append, lambda _asset: None
    FakeJob.comes, startup_update.HOLD_MS, startup_update.outcome = comes, 400, None
    sys.frozen = True
    asked = []

    def press():
        if splash.later:
            asked.append(splash.later[0])
            assert not splash.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            assert not splash.windowFlags() & Qt.WindowType.WindowTransparentForInput
            if later:
                QTest.mouseClick(splash, Qt.MouseButton.LeftButton, pos=(splash.key_rects()[1].center() * splash.zoom).toPoint())
                return
        QTimer.singleShot(20, press)
    QTimer.singleShot(100, press)
    try:
        closes = startup_update.update_first(splash)
    finally:
        del sys.frozen
        updater.UpdateJob, updater.run_installer, updater.cached_installer = kept
    later = splash.later
    splash.hide()
    return closes, ran, asked, later


def test_an_update_can_be_put_off():
    for comes in (False, True):                  # while it downloads, and before it installs
        closes, ran, asked, key = try_update(comes, True)
        assert not closes and not ran and asked == ["Later"] and key is None
        assert startup_update.outcome == (RELEASE[1], RELEASE[3], RELEASE[2]), "it is offered in the window"
    closes, ran, asked, _key = try_update(True, False)
    assert closes and ran and asked, "nobody pressed anything: it comes in"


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
