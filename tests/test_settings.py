"""Every setting does what it says, is found by searching, comes back after a restart, and the theme changes behind its star.
Run: python tests/test_settings.py"""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app.core as core                                                    # noqa: E402

ROOT = Path(tempfile.mkdtemp())
(ROOT / "screen.json").write_text(json.dumps({"screens": [{"name": "desk", "x": 0, "y": 0, "width": 1920, "height": 1080,
                                                           "logicalDpi": 96, "logicalBaseDpi": 96, "dpr": 1}]}))
os.chdir(ROOT)
os.environ["QT_QPA_PLATFORM"] = "offscreen:configfile=screen.json"
core.PROJECTS_DIR, core.USER_DATA_DIR, core.SETTINGS_FILE = ROOT / "p", ROOT, ROOT / "s.json"
core.MEDIA_DIR = ROOT / "assets" / "media"
core.PROJECTS_DIR.mkdir()
core.SETTINGS_FILE.write_text(json.dumps({"language": "tr", "theme_mode": "light", "animations_enabled": False}))

from PySide6.QtCore import QEvent, QObject, Qt                             # noqa: E402
from PySide6.QtTest import QTest                                           # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel                                 # noqa: E402

app = QApplication([])
import app.widgets.name_dialog as name_dialog                              # noqa: E402
import app.widgets.notifications as notifications                          # noqa: E402
notifications.store().save = lambda: None
name_dialog.ask_presentation_name = lambda *k, **m: "Settings"

from app.window.main_window import StageOne                                # noqa: E402

Left = Qt.MouseButton.LeftButton
window = StageOne()
window.recovery_dir = ROOT / "recovery"        # at once: it looks for drafts half a second after it is made
window.resize(1500, 850)
window.show()
QTest.qWait(300)
window.activateWindow()


QTest.qWait(300)
from app import sounds                                                     # noqa: E402
from app.slide_size import slide_size                                      # noqa: E402
from app.widgets.settings_panel import SettingsRow                         # noqa: E402
from app.window.settings import DEFAULTS                                   # noqa: E402

canvas, switches, combos = window.slide_canvas, window.option_switches, window.option_combos


def kept(key):
    return json.loads(core.SETTINGS_FILE.read_text(encoding="utf-8"))[key]


def test_new_presentations_begin_with_the_chosen_size():
    for key, size in (("standard", (720, 540)), ("portrait", (540, 960)), ("square", (540, 540)), ("wide", (960, 540))):
        combos["new_deck_size"].setCurrentIndex(combos["new_deck_size"].findData(key))
        assert kept("new_deck_size") == key
        tab = window.start_blank_slide()
        assert slide_size(window.design_pages[0]) == size == (canvas.slide_w, canvas.slide_h), key
        assert window._pages_signature(window.capture_design_page(), window.project_playlist) == window.saved_signatures[tab], key
        window.save_recovery_copy()
        assert tab not in window.recovery_paths, "an untouched presentation was kept as a draft"


def test_new_text_is_written_as_chosen():
    fonts, sizes = combos["new_text_font"], combos["new_text_size"]
    canvas.items = []
    canvas.place_text(200, 200)
    one = canvas.items[0]
    assert (one["font_family"], one["font"]) == ("Segoe UI", 36), one
    fonts.addItem("Georgia", "Georgia")
    fonts.setCurrentIndex(fonts.findData("Georgia"))
    sizes.setCurrentIndex(sizes.findData(60))
    canvas.finish_inline_edit()
    canvas.release_selection()
    canvas.items = []
    canvas.place_text(200, 200)
    one = canvas.items[0]
    assert (one["font_family"], one["font"]) == ("Georgia", 60) and one["h"] >= 100 and kept("new_text_size") == 60
    canvas.finish_inline_edit()


def test_snapping_goes_and_comes():
    assert canvas.snap_axis(103, 50, [100])[0] == 100
    switches["snap_objects"].setChecked(False)
    assert canvas.snap_axis(103, 50, [100]) == (103, None) and canvas.snap_axis(100, 50, [100]) == (100, None)
    switches["snap_objects"].setChecked(True)
    assert canvas.snap_axis(103, 50, [100])[0] == 100


def test_the_show():
    from app.widgets.solo_show import SoloShow
    pages = window.capture_design_page()

    def picture(on):
        switches["show_hints"].setChecked(on)
        show = SoloShow(window, pages)
        show.resize(800, 450)
        image = show.grab().toImage()
        show.close()
        return image
    assert picture(True) != picture(False)
    for on in (True, False):
        switches["end_page"].setChecked(on)
        show = SoloShow(window, pages)
        show.resize(800, 450)
        ended = []
        show.finished.connect(ended.append)
        show.go(1)
        assert show.at_end == on and bool(ended) != on
        show.close()


def test_contest_sounds():
    made = sounds.Sounds(("go",))
    switches["contest_sounds"].setChecked(False)
    made.play("go")
    assert not made.effects and not sounds.enabled
    switches["contest_sounds"].setChecked(True)
    assert sounds.enabled


def test_whats_new():
    opened = []
    window.show_whats_new_tab = lambda **_k: opened.append(1)
    for on in (False, True):
        switches["whats_new_open"].setChecked(on)
        window.settings["whats_new_seen"] = "1.0"
        window.show_whats_new_once()
        assert bool(opened) == on and window.settings["whats_new_seen"] != "1.0"
    del window.show_whats_new_tab


def test_searching():
    window.open_settings()
    before = [(line, line.isHidden()) for line in window.settings_panel.findChildren(SettingsRow)]

    def seen():
        return [line.findChildren(QLabel)[0].text()
                for line in window.settings_panel.findChildren(SettingsRow) if line.isVisible()]
    window.settings_search.setText("YARISMA ses")
    assert seen() == ["Yarışma sesleri"], seen()
    window.settings_search.setText("qqq")
    assert not seen() and window.settings_nothing.isVisible()
    window.settings_search.clear()
    assert not window.settings_nothing.isVisible() and [(line, line.isHidden()) for line, _was in before] == before
    window.settings_search.setText("ses")
    window.settings_parts["editing"][0].click()
    assert not window.settings_search.text() and window.settings_parts["editing"][1].isVisible()
    assert [(line, line.isHidden()) for line, _was in before] == before


class Watcher(QObject):
    """Stands in for one of the two; methods of living Qt objects cannot be swapped safely."""
    seen = 0

    def eventFilter(self, _watched, _event):
        self.seen += 1
        return False


def test_the_watchers_come_back():
    """The remote and the message boxes are watched again after a change of theme, even one that failed."""
    held = app._shine_message_cards, app._remote_filter
    app._shine_message_cards, app._remote_filter = made = Watcher(app), Watcher(app)
    for one in made:
        app.installEventFilter(one)

    def restyle():
        before = [one.seen for one in made]
        app.sendEvent(window, QEvent(QEvent.Type.User))
        assert before == [one.seen for one in made], "they watched while the window was restyled"
        raise KeyError("restyle")
    window._apply_theme = restyle
    try:
        window.apply_theme()
        raise AssertionError("restyle did not run")
    except KeyError:
        pass
    finally:
        del window._apply_theme
        app._shine_message_cards, app._remote_filter = held
    before = [one.seen for one in made]
    app.sendEvent(window, QEvent(QEvent.Type.User))
    assert all(one.seen > was for one, was in zip(made, before))
    for one in made:
        app.removeEventFilter(one)


def test_the_theme_switch():
    turn, device = window.theme_switch, window.device_theme_check
    for moving in (False, True):                    # without animations at once, with them when the knob has arrived
        window.animations_check.setChecked(moving)
        for key, light in (("dark", False), ("light", True)):
            turn.click()
            QTest.qWait(500 if moving else 0)
            assert window._theme_is_light == light and kept("theme_mode") == key == window.theme_selector.currentData()
            assert turn.isChecked() != light and turn._position == (0 if light else 1) and not device.isChecked()
    # As the device: the switch shows what that is now, and touching it ends that.
    held, window.theme_wants_light = window.theme_wants_light, lambda: False
    device.click()
    assert kept("theme_mode") == "system" and not window._theme_is_light and turn.isChecked()
    window.theme_wants_light = lambda: True
    window.follow_device_theme()
    assert window._theme_is_light and not turn.isChecked() and device.isChecked()
    del window.theme_wants_light
    assert window.theme_wants_light == held
    device.click()
    assert kept("theme_mode") == "light" and not device.isChecked()


def test_an_account_brings_its_settings():
    window.apply_remote_settings({"theme_mode": "light", "snap_objects": False, "new_text_size": 24, "new_deck_size": "square"})
    assert window._theme_is_light and not window.theme_switch.isChecked()
    assert canvas.snap_distance < 0 and canvas.new_text[1] == 24 and window.new_deck_size() == [540, 540]


def test_back_to_the_first_day():
    window.confirm_library_action = lambda _question, action: action()
    window.reset_settings()
    del window.confirm_library_action
    for key, value in DEFAULTS.items():
        assert window.settings[key] == value or key == "language", key
    assert canvas.new_text == ("Segoe UI", 36) and canvas.snap_distance == 8


def test_a_damaged_settings_file():
    window.settings.update(new_text_size="big", new_text_font=None, new_deck_size=7)
    window.apply_options()
    assert canvas.new_text == ("Segoe UI", 36) and window.new_deck_size() is None


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name, flush=True)
    os._exit(0)
