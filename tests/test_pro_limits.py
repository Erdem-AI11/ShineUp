"""What has an end without Pro: live captions, the places in a contest and 3D models. They hold with pro.LIMITED
or pro.ENFORCED.  Run: python tests/test_pro_limits.py, or pytest."""
import os
import sys
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QRectF  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

app = QApplication.instance() or QApplication([])
from app import account as accounts, contest, poll_items, pro  # noqa: E402
from app.captions import Captions  # noqa: E402
from app.core import APP_DIR, LANGUAGE_COLUMNS  # noqa: E402
from app.market import FEATURES  # noqa: E402
from app.widgets.caption_bar import ShowCaptions, note  # noqa: E402
from app.widgets.canvas import SlideCanvas  # noqa: E402
from app.window import editor_models  # noqa: E402


class OnSale:
    def __init__(self, on=True):
        self.on = on

    def __enter__(self):
        self.kept = pro.ENFORCED, pro.LIMITED
        pro.ENFORCED = pro.LIMITED = self.on

    def __exit__(self, *_):
        pro.ENFORCED, pro.LIMITED = self.kept


def captions_on():
    host = QWidget()
    host.resize(960, 540)
    host.settings = {"captions": {"seen": True}}
    show = ShowCaptions(host, [(host, lambda: QRectF(host.rect()))])
    show.host = host

    def start():
        show.captions = Captions(lambda: None, parent=show)
        show.show_on_slides(show.look())
        show.captions.turn("on")
    start()
    show.begin = start
    return show


def test_captions_end_after_their_minutes_and_say_so():
    with OnSale():
        show = captions_on()
        show.captions.turn("silent")
        show.count()
        assert show.spent == 0                               # only what was listened to counts
        show.captions.turn("on")
        for _ in range(pro.CAPTION_MINUTES * 60 - 1):
            show.count()
        assert show.captions.state == "on"
        show.count()
        assert show.captions.state == "spent" and str(pro.CAPTION_MINUTES) in note(show.captions) and show.bars[0].isVisibleTo(show.host)
        show.stop()
        assert show.used_up() and not show.running()         # turned on again in the same show: still over
        show.end_show()
        assert not show.used_up()                            # the next show has its own


def test_captions_have_no_end_without_the_limits():
    with OnSale(False):
        show = captions_on()
        show.spent = 5 * 3600
        show.count()
        assert show.captions.state == "on" and not show.used_up()
        show.stop()


class Editor(editor_models.EditorModelsMixin, QWidget):
    def __init__(self, *slides, master=0):
        super().__init__()
        self.slide_canvas = SlideCanvas()
        self.slide_canvas.has_room = self.room_for_models
        self.design_pages = [{"items": [model() for _ in range(count)]} for count in slides]
        self.design_index = 0
        self.slide_canvas.items = self.design_pages[0]["items"]
        if master:
            self.design_pages[0]["deck_master"] = {"items": [model() for _ in range(master)]}
            for page in self.design_pages:
                page["items"] += [{**model(), "from_master": True} for _ in range(master)]


def model():
    return {"type": "image", "path": "m", "x": 0, "y": 0, "w": 100, "h": 100, "model": {"path": "m.glb"}}


def test_a_presentation_takes_four_models_however_they_come():
    asked, real = [], editor_models.QMessageBox

    class Box:
        Icon, StandardButton, ButtonRole = real.Icon, real.StandardButton, real.ButtonRole

        def __init__(self, _icon, _title, words, *_):
            asked.append(words)
        addButton = lambda self, *_: 1                                                                             # noqa: E731
        exec = deleteLater = clickedButton = lambda self: None                                                     # noqa: E731
    editor_models.QMessageBox = Box
    try:
        with OnSale():
            editor = Editor(1, 2)
            assert editor.model_count() == 3 and editor.room_for_models([model()]) and not asked
            assert not editor.room_for_models([model(), model()]) and str(pro.MODELS) in asked[0]
            canvas = editor.slide_canvas
            canvas.selected = 0
            canvas.duplicate_selected()                      # the fourth
            assert editor.model_count() == 4
            canvas.copy_selected()
            canvas.paste_clipboard()                         # the fifth is not put in
            assert editor.model_count() == 4 and len(asked) == 2
            canvas.paste_items([{"type": "text", "text": "a", "x": 0, "y": 0, "w": 10, "h": 10}], 5, 5)
            assert len(canvas.items) == 3 and len(asked) == 2   # anything else still is
            assert Editor(1, 1, 1, master=1).model_count() == 4   # one on the master counts once, not on every slide
            assert Editor(6).model_count() == 6                 # a presentation that has more stays as it is
        with OnSale(False):
            assert Editor(9).room_for_models([model()]) and len(asked) == 2
    finally:
        editor_models.QMessageBox = real


def test_a_contest_says_how_many_can_join_and_pro_asks_in_its_name():
    for on_sale, places in ((False, None), (True, pro.CONTEST_PLAYERS)):
        with OnSale(on_sale):
            hub = contest.ContestHub(lambda: None, call=lambda *_: "12345", sounds=False)
            hub.enter([{"type": "poll", "poll_id": "a", "contest": True, "correct": 0, "options": ["a", "b"], "question": "?"}])
            assert hub.places == places
            hub.shutdown()
    sent = []
    old = poll_items._call, accounts.account
    poll_items._call = lambda name, body, token=None: sent.append((name, token))
    try:
        for signed_in in (True, False):
            accounts.account = lambda: SimpleNamespace(signed_in=signed_in, token=lambda: "t")
            for on_sale in (True, False):
                with OnSale(on_sale):
                    contest.ask_server("contest_create", {})
                    contest.ask_server("contest_state", {})
    finally:
        poll_items._call, accounts.account = old
    assert [token for _name, token in sent] == ["t"] + [None] * 7


def test_the_pro_page_names_the_same_numbers_in_every_language():
    about = {one["id"]: one["about"] for one in FEATURES}
    for kind, number in (("captions", pro.CAPTION_MINUTES), ("contests", pro.CONTEST_PLAYERS), ("models", pro.MODELS)):
        row = next(line for line in (APP_DIR / "assets" / "ui_languages.tsv").read_text(encoding="utf-8").splitlines()
                   if line.startswith(about[kind] + "\t")).split("\t")
        assert len(row) == len(LANGUAGE_COLUMNS) and all(str(number) in cell for cell in row), kind


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
