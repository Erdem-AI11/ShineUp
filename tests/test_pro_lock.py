"""What only Pro has is closed while Pro is still to come: a short word instead of it, nothing already in a presentation is lost,
and what everyone has keeps no end.  Run: python tests/test_pro_lock.py, or pytest."""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication.instance() or QApplication([])
import app.core as core  # noqa: E402
from app import pro  # noqa: E402

ROOM = Path(tempfile.mkdtemp(prefix="shineup-lock-"))




class Window:
    """What app.pro asks of the main window."""

    def __init__(self, **settings):
        self.settings, self.page = settings, False

    def pro_status(self):
        return {"is_pro": False}


def with_window(window, check):
    old = pro.main_window
    pro.main_window = lambda: window
    try:
        check()
    finally:
        pro.main_window = old


def test_closed_for_all_and_open_only_to_its_makers():
    assert pro.LOCKED and pro.LIMITED and not pro.ENFORCED

    def closed():
        assert not pro.allowed() and not pro.unlimited()

    def opened():
        assert pro.allowed() and pro.unlimited()
    with_window(Window(try_pro=False), closed)
    with_window(Window(), opened)                           # the makers' own copy
    with_window(None, closed)
    sys.frozen = True
    try:
        with_window(Window(try_pro=True), closed)           # an installed copy has no such switch
        assert not pro.can_try()
    finally:
        del sys.frozen


def test_limits_have_a_switch_of_their_own():
    pro.LIMITED = False

    def check():
        assert pro.unlimited() and not pro.allowed()
    try:
        with_window(Window(try_pro=False), check)
    finally:
        pro.LIMITED = True


def test_the_word_instead_leads_nowhere_unless_asked():
    said, old = [], QMessageBox.exec
    from PySide6.QtWidgets import QWidget

    class Host(QWidget):
        settings, opened = {}, 0

        def pro_status(self):
            return {"is_pro": False}

        def open_pro(self):
            self.opened += 1
    host = Host()
    QMessageBox.exec = lambda box: said.append(box.text())
    try:
        with_window(host, pro.offer)
        assert len(said) == 1 and "Shine Up Pro" in said[0] and not host.opened
        QMessageBox.exec = lambda box: next(b for b in box.buttons() if b.text() == "Shine Up Pro").click()
        with_window(host, pro.offer)
        assert host.opened == 1
    finally:
        QMessageBox.exec = old


def test_presentations_keep_their_pro_transitions():
    from app.window.morph_pairs import choose_transition
    page = {"items": [], "transition": "cube"}
    choose_transition(page, "cube")
    assert page["transition"] == "cube"
    from app.graphics import TRANSITIONS
    assert set(pro.TRANSITIONS) <= set(TRANSITIONS)


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
