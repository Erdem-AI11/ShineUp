"""Shine Up Pro says that it is still to come, in the bar and on its page, until the account has it.
Run: python tests/test_pro_soon.py, or pytest."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

app = QApplication.instance() or QApplication([])

import tempfile  # noqa: E402
from app import core  # noqa: E402
from app.core import msg  # noqa: E402
core.SETTINGS_FILE = Path(tempfile.mkdtemp()) / "settings.json"      # a key code kept on this computer is not for the test
from app.widgets.nav_bar import NavBar  # noqa: E402
from app.widgets.pro_page import ProPage, pro_state  # noqa: E402
from app.window.market import MarketMixin  # noqa: E402


class Window(MarketMixin):
    def __init__(self):
        self.nav_bar = NavBar([(name, "home", lambda: None) for name in ("Home", "All presentations", "Shine Up Pro")], [], QPushButton())
        self.pro_page = self.build_pro_page()


def test_the_bar_and_the_page_say_coming_soon():
    window = Window()
    pro = next(b for b in window.nav_bar.places if b.label == "Shine Up Pro")
    assert pro.note == "Coming soon" and str(msg("Coming soon")) in pro.accessibleName()
    assert window.pro_page.chip.text() == str(msg("Coming soon"))
    assert all(not b.note for b in window.nav_bar.places if b is not pro)
    window.set_pro_state(pro_state({"plan": "pro"}))
    assert not pro.note and window.pro_page.chip.text() == str(msg("You have Pro"))
    window.set_pro_state(pro_state(None))
    assert pro.note == "Coming soon"


def test_the_word_leaves_before_the_names():
    bar = Window().nav_bar
    if not bar.top:
        return
    seen = []
    for width in range(1500, 300, -20):
        bar.resize(width, bar.height())
        bar.arrange()
        state = bar.places[0].named, bar.places[0].noted
        if not seen or seen[-1] != state:
            seen.append(state)
    assert seen[:2] == [(True, True), (True, False)] and not seen[-1][0], seen


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
