"""Two people editing one presentation: the code, the changes, and who is let in, over this computer's own network.
Run: python tests/test_together.py, or pytest."""
import os
import random
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from app import together  # noqa: E402

FOLDER = Path(tempfile.mkdtemp())


class View:
    """Slides without an editor."""

    def __init__(self, pages=()):
        self.slides, self.names, self.held = list(pages), {}, set()

    def ready(self):
        return True

    def pages(self):
        together.name_pages(self.slides)
        for page in self.slides:
            together.name_items(page["items"])
        return self.slides

    def take(self, ops, shared):
        together.apply_to_pages(self.slides, ops, shared, lambda page: [page.setdefault("undo", [])])

    def holding(self):
        return self.held

    def place(self):
        return 1

    def hold(self, names, _first):
        self.names = names

    def file_came(self, _path):
        pass


def thing(**more):
    return {"type": "text", "text": "a", "x": 1, "y": 2, "w": 30, "h": 10, "color": QColor("#ffffff"), **more}


def slide(*items):
    return {"background": QColor("#112233"), "items": list(items)}


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def until(true, ms=5000):
    for _ in range(ms // 10):
        if true():
            return True
        wait(10)
    return False


def meet(*pages):
    host = together.Host(View(pages), "Ali", "Deneme", FOLDER / "host")
    assert host.open(["127.0.0.1"])
    guest = together.Guest(View(), "Ayşe", host.code, FOLDER / "guest")
    guest.arrived.connect(lambda _title, slides: guest.view.slides.extend(slides))
    guest.open()
    assert until(lambda: guest.status == "together" == host.status)
    return host, guest


def same(host, guest):
    marks = [one.content.fingerprint(together.Shared.of(one.view.pages())) for one in (host, guest)]
    return marks[0] == marks[1]


def refused(code):
    guest = together.Guest(View(), "X", code, FOLDER / "x")
    guest.open()
    assert until(lambda: guest.status == "ended", 8000)
    return guest.why


def test_code_holds_the_address():
    for address, letters in (("192.168.1.37", 9), ("10.2.3.4", 10), ("172.20.1.9", 10), ("25.44.1.200", 12)):
        for port in (8810, 8825):
            code = together.make_code(address, port)
            assert len(together.plain(code)) == letters
            assert together.read_code(code.lower().replace("-", " ").replace("0", "o")) == (address, port)
    assert together.read_code("ABC") is None and together.read_code("ÇÖÜ-123-456") is None


def test_changes_arrive_and_objects_in_hand_are_named():
    photo = FOLDER / "photo.png"
    photo.write_bytes(random.randbytes(700_000))
    host, guest = meet(slide(thing(), thing(type="image", path=str(photo)), thing(path="model-1", poster="A" * 90_000)))
    mine, theirs = host.view.slides[0]["items"], guest.view.slides[0]["items"]
    assert until(lambda: Path(theirs[1]["path"]).is_file())
    assert Path(theirs[1]["path"]).read_bytes() == photo.read_bytes() and theirs[2]["poster"] == "A" * 90_000
    theirs[0]["x"] = 77
    mine[0]["text"] = "b"
    guest.view.held = {(guest.view.slides[0]["uid"], theirs[0]["uid"])}
    assert until(lambda: mine[0]["x"] == 77 and theirs[0]["text"] == "b" and host.view.names)
    assert list(host.view.names.values()) == ["Ayşe"]
    assert refused(host.code) == "full"
    host.end()
    assert until(lambda: guest.status == "ended") and guest.why == "bye"


def test_only_the_right_code_lets_in():
    host, guest = meet(slide(thing()))
    wrong = together.make_code("127.0.0.1", host.server.serverPort())
    before = host.code
    for _ in range(together.WRONG_TRIES):
        assert refused(wrong) == "code"
    assert host.code != before and host.status == "together"
    host.end()
    assert until(lambda: guest.status == "ended")


def test_both_end_with_the_same_slides():
    rnd = random.Random(7)
    host, guest = meet(slide(thing(), thing()), slide())

    def edit(slides):
        page, luck = rnd.choice(slides), rnd.random()
        items = page["items"]
        if luck < .5 and items:
            rnd.choice(items)[rnd.choice("xywh")] = rnd.randint(0, 900)
        elif luck < .65:
            items.insert(rnd.randint(0, len(items)), thing(text=str(rnd.random())))
        elif luck < .72 and items:
            items.pop(rnd.randrange(len(items)))
        elif luck < .8:
            rnd.shuffle(items)
        elif luck < .85:
            page["background"] = QColor(rnd.randint(0, 255), 0, 0)
        elif luck < .9:
            slides.insert(rnd.randint(0, len(slides)), slide(thing()))
        elif luck < .93 and len(slides) > 2:
            slides.pop(rnd.randrange(len(slides)))
        elif luck < .96:
            rnd.shuffle(slides)
        elif items:
            items.append(dict(rnd.choice(items)))
    for step in range(200):
        edit(host.view.slides)
        edit(guest.view.slides)
        wait(rnd.choice((0, 3, 20)))
        if step == 100:
            guest.line.socket.abort()           # the Wi-Fi drops for a moment
    assert until(lambda: guest.status == "together" and not guest.unsure and same(host, guest), 9000)
    host.end()


def test_undo_leaves_the_other_ones_work():
    page = slide(thing(uid="a"), thing(uid="b"))
    page["uid"] = "p"
    shared = together.Shared.of([page])
    page["undo"] = [{"items": [dict(item) for item in page["items"]], "selected": 1, "background": QColor("red")}]
    ops = [["item", "p", "a", {"x": 50}, []], ["item+", "p", "c", together.fields_of(thing(text="new"))], ["item-", "p", "b"]]
    for op in ops:
        assert shared.apply(op)
    together.apply_to_pages([page], ops, shared, lambda one: [one["undo"]])
    before = page["undo"][0]["items"]
    assert [item["uid"] for item in before] == ["a", "c"] and before[0]["x"] == 50


def test_no_place_on_this_computer_is_taken_from_the_other_side():
    content = together.Content(FOLDER / "c")
    for path in ("C:/Windows/win.ini", r"\\server\share\a.png", "/etc/passwd"):
        assert content.unpack({"path": path}) == {"path": ""}
    assert content.unpack({"path": {"$f": "../../a.png"}}) == {"path": ""}
    assert content.unpack({"path": "model-1"}) == {"path": "model-1"}


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
