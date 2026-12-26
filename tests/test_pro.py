"""The door to Shine Up Pro and what the server said about the membership.  Run: python tests/test_pro.py, or pytest."""
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

app = QApplication.instance() or QApplication([])
from app import account as accounts, contest_results as store, core, pro  # noqa: E402
from app.themes import THEMES  # noqa: E402

HOLD = tempfile.TemporaryDirectory()
core.SETTINGS_FILE = Path(HOLD.name) / "settings.json"          # the owner's own sign-in is not touched
PRO = {"plan": "pro", "until": None, "used": 0, "limit": 0}


def signed_in(name="a"):
    me = accounts.Account()
    me.session = None
    me._keep({"access_token": "t", "refresh_token": "r", "expires_in": 3600, "user": {"id": name}})
    return me


def answering(me, answer):
    """Asks for the plan while the server answers so (an exception is raised)."""
    def call(*_args, **_more):
        if isinstance(answer, Exception):
            raise answer
        return answer
    old, accounts._call = accounts._call, call
    try:
        return me.plan()
    except accounts.AccountError:
        return "no answer"
    finally:
        accounts._call = old


def test_without_the_pro_part_the_app_shows_none_of_it():
    old = dict(pro._parts)
    pro._parts[""] = False
    folder, store.results_folder = store.results_folder, lambda: Path(HOLD.name) / "none"
    try:
        from app.widgets.contest_results import ResultsWindow
        assert pro.part("brand_kit") is None and "brand|x" not in THEMES and "minimal" in THEMES
        host = QWidget()
        window = ResultsWindow(host)
        assert not window.can_report and window.reports.isHidden()
    finally:
        store.results_folder = folder
        pro._parts.clear()
        pro._parts.update(old)


def test_the_membership_lasts_some_days_without_internet():
    me = signed_in()
    assert me.kept_plan() is None
    assert answering(me, PRO) == PRO and me.kept_plan() == PRO
    assert answering(me, accounts.AccountError("No connection to the internet.")) == "no answer" and me.kept_plan() == PRO
    me.session = accounts.load_session()                       # the app was closed and opened
    assert me.kept_plan() == PRO
    me._keep({"access_token": "t2", "refresh_token": "r2", "expires_in": 3600, "user": {"id": "a"}})
    assert me.kept_plan() == PRO                               # a fresh token keeps it
    day = 86400
    for age, kept in ((accounts.OFFLINE_DAYS - .1, PRO), (accounts.OFFLINE_DAYS + .1, None), (-3, None)):
        me.session["plan"]["at"] = time.time() - age * day
        assert me.kept_plan() == kept, age


def test_it_ends_with_pro_itself_and_with_the_account():
    me = signed_in()
    for until, open_ in (("2000-01-01T00:00:00+00:00", False), ("2999-01-01T00:00:00+00:00", True), ("nonsense", False)):
        answering(me, {**PRO, "until": until})
        assert bool(me.kept_plan()) == open_, until
    answering(me, {**PRO, "plan": "free"})
    assert me.kept_plan()["plan"] == "free"                    # the server's no replaces its earlier yes
    answering(me, PRO)
    me._keep({"access_token": "t", "refresh_token": "r", "expires_in": 3600, "user": {"id": "b"}})
    assert me.kept_plan() is None                              # another account
    me.session["plan"] = "broken"
    assert me.kept_plan() is None
    me.session = None
    assert me.kept_plan() is None


if __name__ == "__main__":
    for name, check in list(globals().items()):
        if name.startswith("test_"):
            check()
            print("ok", name)
