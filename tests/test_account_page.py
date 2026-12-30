"""Settings → Account, Privacy and Shine Up Pro: signing in and out inside the page, the key code, and the choices that
belong to them. The server is made up here.  Run: python tests/test_account_page.py"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import apart                                                               # noqa: E402,F401
import app.core as core                                                    # noqa: E402

ROOT = Path(tempfile.mkdtemp())
(ROOT / "screen.json").write_text(json.dumps({"screens": [{"name": "desk", "x": 0, "y": 0, "width": 1920, "height": 1080,
                                                           "logicalDpi": 96, "logicalBaseDpi": 96, "dpr": 1}]}))
os.chdir(ROOT)
os.environ["QT_QPA_PLATFORM"] = "offscreen:configfile=screen.json"
core.PROJECTS_DIR, core.USER_DATA_DIR, core.SETTINGS_FILE = ROOT / "p", ROOT, ROOT / "s.json"
core.MEDIA_DIR = ROOT / "assets" / "media"
core.PROJECTS_DIR.mkdir()
core.SETTINGS_FILE.write_text(json.dumps({"language": "en", "theme_mode": "light", "animations_enabled": False, "try_pro": False}))

from PySide6.QtCore import QEvent, QPointF, Qt                             # noqa: E402
from PySide6.QtGui import QMouseEvent                                      # noqa: E402
from PySide6.QtTest import QTest                                           # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox                    # noqa: E402

app = QApplication([])
import test_pro_key as keys                                                # noqa: E402  (its codes, and its public key)
import app.widgets.notifications as notifications                          # noqa: E402
from app import account as accounts, pro, pro_key                          # noqa: E402
notifications.store().save = lambda: None
core.SETTINGS_FILE = ROOT / "s.json"

asked, server = [], {"plan": "free", "files": [], "down": False}
USER = {"id": "u1", "email": "a@b.co", "created_at": "2026-12-20T10:00:00Z", "app_metadata": {"provider": "email"}}


def call(method, path, body=None, token=None, headers=None, raw=None, timeout=30):
    asked.append((method, path.split("?")[0], path, body))
    if server["down"]:
        raise accounts.AccountError("No connection to the internet.")
    if path == "/auth/v1/settings":
        return {"external": {"google": True, "email": True, "azure": False}}
    if path == "/auth/v1/verify":
        if body["token"] != "123456":
            raise accounts.AccountError("The code is wrong or has expired. Ask for a new one.", 403)
        return {"access_token": "t", "refresh_token": "r", "expires_in": 3600, "user": USER}
    if path == "/auth/v1/user":
        return USER
    if path.endswith("/my_plan"):
        return {"plan": server["plan"], "until": None, "used": 1024, "limit": 1024 ** 3}
    if "/cloud_projects" in path:
        time.sleep(server.pop("slow", 0))
        return server["files"]
    if "/profiles" in path and method == "GET":
        return [{"display_name": "Deniz", "avatar": None}]
    if "/shared_projects" in path or "/user_settings" in path or "/object/list/" in path:
        return []
    return {}


accounts._call = call
from app.window.main_window import StageOne                                # noqa: E402

window = StageOne()
window.recovery_dir = ROOT / "recovery"
window.resize(1500, 850)
window.show()
QTest.qWait(300)
sign_in, me = window.sign_in, accounts.account()


def soon(check, wait=3000):
    end = time.monotonic() + wait / 1000
    while time.monotonic() < end:
        if check():
            return True
        rest(20)
    return check()


def rest(ms):
    """Waits as the running app does: QTest.qWait alone never lets the threads that ask the server go on."""
    QTest.qWait(ms // 2)
    time.sleep(ms / 2000)


def went(path):
    return [one for one in asked if one[1] == path]


def log_in(opened=False):
    if not opened:
        window.open_account()
    sign_in.email_field.setText("a@b.co")
    sign_in.email_button.click()
    assert soon(lambda: sign_in.face == 1 and sign_in.email_button.isEnabled())
    sign_in.code_field.setText("123 456")
    sign_in.check_code()
    assert soon(lambda: me.signed_in and not sign_in.isVisible())


def test_nothing_is_asked_before_the_page_is_opened():
    assert not went("/auth/v1/settings")
    window.account_button.click()
    assert window.pages.currentWidget() is window.settings_page and window.settings_open == "account"
    assert soon(lambda: sign_in.email_field.isVisible() and sign_in.provider_buttons["google"].isVisible())
    assert not sign_in.provider_buttons["azure"].isVisible() and not any(card.isVisible() for card in window.account_cards)


def test_without_internet_it_can_be_tried_again():
    server["down"], sign_in.asked = True, False
    sign_in.open()
    assert soon(sign_in.retry.isVisible)
    server["down"] = False
    sign_in.retry.click()
    assert soon(lambda: "account is made" in sign_in.ways_note.text()) and not sign_in.retry.isVisible()


def test_a_wrong_address_and_a_wrong_code():
    sign_in.email_field.setText("nobody")
    sign_in.email_button.click()
    assert sign_in.face == 0 and sign_in.status.text() == "Check the email address." and not went("/auth/v1/otp")
    sign_in.email_field.setText("a@b.co")
    sign_in.email_button.click()
    assert soon(lambda: sign_in.face == 1) and "a@b.co" in sign_in.code_lead.text()
    sign_in.code_field.setText("12")
    sign_in.check_code()
    assert "code from the email" in sign_in.status.text() and not went("/auth/v1/verify")
    sign_in.code_field.setText("999999")
    sign_in.check_code()
    assert soon(lambda: "wrong or has expired" in sign_in.status.text()) and not me.signed_in and sign_in.email_button.isEnabled()


def test_signed_in_the_page_shows_the_account():
    log_in()
    assert soon(lambda: window.account_profile.name.text() == "Deniz")
    assert window.account_profile.email.text() == "a@b.co" and window.account_way.text() == "A code by email"
    assert "2026" in window.account_since.text()
    assert not window.cloud_card.isVisible(), "the cloud is for Pro"
    server["files"] = [{"slug": "x", "name": "Old", "size": 5, "edited_at": "2026-12-01T00:00:00Z"}]
    window.refresh_account_settings(ask=True)
    assert soon(window.cloud_card.isVisible), "what is there can still be fetched"
    assert not window.cloud_part.backup.isVisible() and not window.auto_backup_row.isVisible()
    server["plan"] = "pro"
    window.refresh_account_settings(ask=True)
    assert soon(window.cloud_part.backup.isVisible) and window.auto_backup_row.isVisible()
    # An answer that was asked for earlier but comes later does not take the newer one's place.
    server.update(plan="free", slow=.4)
    window.refresh_account_settings(ask=True)
    assert soon(lambda: "slow" not in server)
    server["plan"] = "pro"
    window.refresh_account_settings(ask=True)
    for _ in range(40):
        rest(20)
    assert window.cloud_part.backup.isVisible() and window.auto_backup_row.isVisible()
    server.update(plan="free", files=[])


def test_the_cards_are_never_drawn_squeezed():
    from PySide6.QtCore import QObject
    window.sign_out_account()
    QTest.qWait(200)
    drawn = []

    class Watch(QObject):
        def eventFilter(self, one, event):
            if event.type() == QEvent.Type.Paint:
                drawn.append(one.height())
            return False
    watch = Watch()
    window.account_profile.installEventFilter(watch)
    log_in()
    assert soon(lambda: bool(drawn)) and min(drawn) >= window.account_profile.minimumSizeHint().height(), drawn
    window.account_profile.removeEventFilter(watch)
    assert soon(lambda: window.account_profile.name.text() == "Deniz")


def test_a_new_name_goes_to_the_server():
    window.account_profile.name.setText("Deniz K.")
    window.account_profile.save_name()
    assert soon(lambda: any(one[0] == "POST" and one[3].get("display_name") == "Deniz K." for one in went("/rest/v1/profiles")))


def test_my_data_is_whole():
    data = me.my_data()
    assert data["account"]["email"] == "a@b.co" and data["profile"][0]["display_name"] == "Deniz" and "share_codes" in data
    assert "t" != json.dumps(data) and "access_token" not in json.dumps(data) and "refresh_token" not in json.dumps(data)


def test_out_here_and_everywhere():
    window.sign_out_everywhere()
    assert soon(lambda: not me.signed_in and sign_in.isVisible()) and any("scope=global" in one[2] for one in asked)
    assert soon(lambda: window.account_note.text() == "You are signed out on all computers.") and not accounts.session_file().exists()
    log_in()
    window.sign_out_account()
    assert not me.signed_in and sign_in.isVisible() and any("scope=local" in one[2] or not QTest.qWait(200) for one in asked)


def test_signing_in_goes_on_with_what_was_wanted():
    window.start_blank_slide()
    went_on = []
    assert window.together_name(lambda: went_on.append(window.pages.currentWidget())) is None
    log_in(opened=True)
    assert soon(lambda: bool(went_on)) and went_on == [window.create_page]
    window.open_account()
    assert window.__dict__.get("_after_sign_in") is None


def test_a_shared_computer_signs_out_as_it_closes():
    window.sign_out_at_close()
    assert me.signed_in, "only where it was asked for"
    window.option_switches["sign_out_at_close"].setChecked(True)
    window.sign_out_at_close()
    assert not me.signed_in
    window.option_switches["sign_out_at_close"].setChecked(False)
    window.refresh_account_settings()


def test_deleting_asks_first():
    log_in()
    old = QMessageBox.question
    try:
        QMessageBox.question = lambda *_: QMessageBox.StandardButton.No
        window.delete_account()
        assert me.signed_in and not went("/rest/v1/rpc/delete_my_account")
        QMessageBox.question = lambda *_: QMessageBox.StandardButton.Yes
        window.delete_account()
        assert soon(lambda: not me.signed_in) and went("/rest/v1/rpc/delete_my_account")
        assert soon(lambda: window.account_note.text() == "Your account was deleted.") and sign_in.isVisible()
        for _ in range(15):
            rest(20)
        assert window.account_note.text() == "Your account was deleted.", "a late answer took its place"
    finally:
        QMessageBox.question = old


def test_a_key_code_opens_pro_in_the_whole_app():
    note = next(b for b in window.nav_bar.places if b.label == "Shine Up Pro")
    assert not pro.allowed() and not pro.unlimited() and note.note
    window.open_pro()
    window.pro_page.key_button.click()
    assert window.settings_open == "pro" and window.pages.currentWidget() is window.settings_page
    clip = []
    old, QApplication.clipboard = QApplication.clipboard, staticmethod(lambda: type("Clip", (), {"text": lambda _self: clip[0]})())
    try:
        clip[:] = ["shopping list"]
        window.key_button.click()
        assert "not a Shine Up key code" in window.key_note.text() and not pro.allowed()
        clip[:] = [f" {keys.code(9)}\n"]
        window.key_button.click()
    finally:
        QApplication.clipboard = old
    assert pro.allowed() and pro.unlimited() and not note.note and pro.mark() == "Pro"
    assert window.key_kept_row.isVisible() and not window.key_row.isVisible() and "is open" in window.key_note.text()
    assert "key code" in window.pro_words.text()
    window.open_pro()
    assert window.pro_page.chip.text() == "You have Pro" and not window.pro_page.key_button.isVisible()
    window.refresh_pro_status()                       # signed out: the account has none, the code still counts
    assert pro.allowed()


def test_removing_it_closes_pro_again():
    window.open_settings_part("pro")
    window.confirm_library_action = lambda _question, action: action()
    window.remove_key_code()
    del window.confirm_library_action
    assert not pro.allowed() and window.key_row.isVisible() and pro_key.current() is None
    window.key_field.setText(keys.code(10))           # typed or pasted into the field: no button is needed
    assert pro.allowed() and window.key_field.text() == ""
    pro_key.forget()
    window.tell_pro_windows()


def test_a_small_window_keeps_everything_in_reach():
    window.open_settings_part("about")
    bar = window.nav_bar
    for size in ((980, 640), (900, 420), (560, 620), (420, 480), (340, 480)):
        window.resize(*size)
        QTest.qWait(60)
        assert not window.library_viewport.verticalScrollBar().isVisible(), size
        tab, tabs = window.settings_parts["account"][0], window.settings_tabs
        tabs.ensureWidgetVisible(tab)
        assert tabs.viewport().rect().contains(tab.mapTo(tabs.viewport(), tab.rect().center())), size
        shown = [part.geometry() for part in (*bar.places, bar.search, bar.more) if part.isVisible()]
        assert not any(a.adjusted(1, 1, -1, -1).intersects(b) for n, a in enumerate(shown) for b in shown[n + 1:]), (size, shown)
    window.resize(1500, 850)
    QTest.qWait(60)


def test_the_page_says_the_same_in_another_language():
    window.language_selector.setCurrentIndex(window.language_selector.findData("tr"))
    assert window.pro_words.text() == "Bu bilgisayarda açık değil." and window.key_button.text() == "Yapıştır"
    assert window.option_combos["new_deck_size"].itemText(0) == "Yatay (16:9)" and window.option_combos["hint_seconds"].itemText(1) == "5 sn"
    window.language_selector.setCurrentIndex(window.language_selector.findData("en"))


def click(show, x, y):
    for kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
        spot = QPointF(show.width() * x, show.height() * y)
        QApplication.sendEvent(show, QMouseEvent(kind, spot, QPointF(show.mapToGlobal(spot)), Qt.MouseButton.LeftButton,
                                                 Qt.MouseButton.LeftButton if kind == QEvent.Type.MouseButtonPress else Qt.MouseButton.NoButton,
                                                 Qt.KeyboardModifier.NoModifier))


def test_the_show_does_as_the_settings_say():
    from app.widgets.solo_show import SoloShow
    switch, combos = window.option_switches, window.option_combos
    pages = [{"background": "#ffffff", "items": [], "speaker_notes": f"note {n}"} for n in range(4)]
    combos["hint_seconds"].setCurrentIndex(combos["hint_seconds"].findData(10))
    show = SoloShow(window, pages, 1)
    show.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    show.resize(960, 540)
    show.show()
    assert show.hint_idle.interval() == 10000
    click(show, .2, .5)
    assert show.index == 0
    switch["tap_left_back"].setChecked(False)
    click(show, .2, .5)
    assert show.index == 1
    switch["tap_turns"].setChecked(False)
    click(show, .8, .5)
    assert show.index == 1
    show.set_screen_mode("black")
    click(show, .8, .5)
    assert show.screen_mode == "" and show.index == 1, "a blanked screen always comes back"
    switch["tap_turns"].setChecked(True)
    switch["tap_left_back"].setChecked(True)
    assert show.phone_state()["notes"] == "note 1" and show.board_button_rect() is not None
    switch["phone_notes"].setChecked(False)
    switch["show_board_button"].setChecked(False)
    switch["show_caption_button"].setChecked(False)
    assert show.phone_state()["notes"] == "" and show.board_button_rect() is None and show.caption_button_rect() is None
    for key in ("phone_notes", "show_board_button", "show_caption_button"):
        switch[key].setChecked(True)
    show.at_end = True
    show.reject()


def test_links_and_results_stay_in_when_told_so():
    from types import SimpleNamespace
    import app.slide_links as links
    from app import contest_results
    from app.widgets.contest_results import keep_results
    opened, old = [], links.open_address
    links.open_address = opened.append
    from app.widgets.solo_show import SoloShow
    page = {"background": "#ffffff", "items": [{"type": "shape", "shape": "rectangle", "x": 100, "y": 100, "w": 300, "h": 200, "color": "#ff0000",
                                                "link": {"kind": "url", "url": "https://example.com"}}]}
    show = SoloShow(window, [page], 0)
    show.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    show.resize(960, 540)
    show.show()
    try:
        click(show, .25, .35)
        assert opened == ["https://example.com"]
        window.option_switches["open_links"].setChecked(False)
        click(show, .25, .35)
        assert len(opened) == 1 and show.index == 0 and not show.at_end
    finally:
        links.open_address = old
        window.option_switches["open_links"].setChecked(True)
        show.reject()
    polls = SimpleNamespace(contest=SimpleNamespace(results=lambda: {"players": [], "questions": []}))
    window.option_switches["keep_contest_results"].setChecked(False)
    assert keep_results(polls, "a")["path"] is None and not contest_results.kept()
    window.option_switches["keep_contest_results"].setChecked(True)
    assert keep_results(polls, "a")["path"].is_file()


def test_editing_and_video_choices():
    combos = window.option_combos
    combos["new_slide_transition"].setCurrentIndex(combos["new_slide_transition"].findData("fade"))
    assert window.blank_design_page()["transition"] == "fade"
    window.settings["new_slide_transition"] = "cube"
    assert "transition" not in window.blank_design_page(), "one of Pro's is no everyday choice"
    combos["new_slide_transition"].setCurrentIndex(combos["new_slide_transition"].findData("none"))
    assert "transition" not in window.blank_design_page()
    combos["recovery_seconds"].setCurrentIndex(combos["recovery_seconds"].findData(60))
    assert window.recovery_timer.interval() == 60000
    window.put_options(video_quality="720", video_seconds=7, video_motion=False)      # as the video window does
    window.option_switches["end_page"].toggle()
    kept = json.loads(core.SETTINGS_FILE.read_text(encoding="utf-8"))
    assert (kept["video_quality"], kept["video_seconds"], kept["video_motion"]) == ("720", 7, False)


def test_the_home_page_keeps_quiet():
    folder = core.PROJECTS_DIR / "Secret"
    folder.mkdir()
    (folder / "project.json").write_text(json.dumps({"name": "Secret", "slides": []}))
    window.refresh_recent_activity()
    assert not window.home_continue.isHidden() or not window.recent_rows_container.isHidden()
    window.option_switches["home_recent_list"].setChecked(False)
    assert window.recent_rows_container.isHidden() and window.home_list_head.isHidden()
    window.option_switches["home_recent_list"].setChecked(True)


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name, flush=True)
    os._exit(0)
