"""The whiteboard: writing, rubbing out, pages, keeping them and turning them into slides.
Run: python tests/test_board.py, or pytest."""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

app = QApplication.instance() or QApplication([])

from app import board as pages  # noqa: E402
from app.widgets.board_view import Board  # noqa: E402

FOLDERS = []


def new_folder():
    FOLDERS.append(tempfile.TemporaryDirectory())
    return Path(FOLDERS[-1].name) / "board"


def new_board(folder=None, parent=None, size=(960, 540)):
    made = Board(parent, folder or new_folder())
    made.resize(*size)
    made.trail.places = lambda event: [event.position()]
    made.show()
    return made


def draw(board, *points):
    def send(kind, at):
        button = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseMove else Qt.MouseButton.LeftButton
        QApplication.sendEvent(board, QMouseEvent(kind, QPointF(*at), board.mapToGlobal(QPointF(*at)), button,
                                                  Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    send(QEvent.Type.MouseButtonPress, points[0])
    for a, b in zip(points, points[1:]):
        for k in range(1, 21):
            send(QEvent.Type.MouseMove, (a[0] + (b[0] - a[0]) * k / 20, a[1] + (b[1] - a[1]) * k / 20))
    send(QEvent.Type.MouseButtonRelease, points[-1])


def ink_at(board, x, y):
    return board.grab().toImage().pixelColor(x, y).name()


def test_a_line_looks_the_same_while_and_after_it_is_drawn():
    board = new_board()
    board.begin("pen", QPointF(100, 100))
    way = [QPointF(100 + k * 4, 100 + (k % 30) * 5) for k in range(1, 120)]
    for at in way:
        board.move("pen", [at])
    during = board.grab().toImage()
    board.end("pen")
    after = board.grab().toImage()
    bar = board.bar.geometry()
    away = max((max(abs(during.pixelColor(x, y).red() - after.pixelColor(x, y).red()) for x in range(90, 600, 3)), y)
               for y in range(90, bar.top(), 3))
    assert away[0] < 60, away
    assert len(board.book.now.items) == 1


def test_undo_redo_clear_and_a_dot():
    board = new_board()
    draw(board, (100, 100), (300, 100))
    draw(board, (500, 200))
    assert ink_at(board, 200, 100) == "#111827" == ink_at(board, 500, 200)
    board.undo_key.click()
    assert ink_at(board, 500, 200) == "#ffffff" and len(board.book.now.items) == 1
    board.redo_key.click()
    board.clear_key.click()
    assert not board.book.now.items and not board.clear_key.isEnabled()
    board.undo_key.click()
    assert len(board.book.now.items) == 2


def test_the_eraser_takes_only_what_it_touches():
    board = new_board()
    draw(board, (100, 100), (500, 100))
    draw(board, (100, 300), (500, 300))
    before = board.book.now.items[1]
    board.tools["eraser"].click()
    draw(board, (300, 60), (300, 140))
    items = board.book.now.items
    assert len(items) == 3 and before in items
    assert ink_at(board, 300, 100) == "#ffffff" and ink_at(board, 200, 100) == ink_at(board, 400, 100) == "#111827"
    draw(board, (700, 60), (700, 140))          # nothing there: nothing to undo
    board.undo_key.click()
    assert len(board.book.now.items) == 2


def test_the_thickness_bar():
    board = new_board()
    bar = board.thickness
    first = board.size_at["pen"]
    QTest.mousePress(bar, Qt.MouseButton.LeftButton, pos=QPoint(bar.width() - 2, 20))
    assert board.size_at["pen"] == 22 > first and board.sample.isVisible()
    QTest.mouseMove(bar, QPoint(0, 20))
    QTest.mouseRelease(bar, Qt.MouseButton.LeftButton, pos=QPoint(bar.width() - 2, 20))
    assert not board.sample.isVisible() and not board.book.now.items
    bar.pull(bar.width())
    draw(board, (100, 100), (300, 100))
    assert ink_at(board, 200, 109) == "#111827" and ink_at(board, 200, 114) == "#ffffff"
    board.tools["eraser"].click()           # every tool has its own thickness
    assert board.size_at["eraser"] == 28 and .3 < bar.at < .6
    board.tools["pen"].click()
    assert bar.at == 1


def test_a_dark_ground_turns_the_ink_and_undo_brings_it_back():
    board = new_board()
    draw(board, (100, 100), (300, 100))
    board.tools["highlighter"].click()
    draw(board, (100, 200), (300, 200))
    board.look(ground="black")
    assert ink_at(board, 200, 100) == "#ffffff" and ink_at(board, 600, 100) == pages.GROUNDS["black"]
    assert ink_at(board, 200, 200) not in ("#ffffff", pages.GROUNDS["black"])
    board.undo_key.click()
    assert ink_at(board, 200, 100) == "#111827" and board.book.now.ground == "white"


def test_pages_are_kept_and_the_board_opens_blank():
    folder = new_folder()
    board = new_board(folder)
    assert not board.next_key.isEnabled()
    draw(board, (100, 100), (300, 100))
    board.look(lines="squares")
    board.next_key.click()
    assert board.count.words == "2 / 2" and board.book.now.lines == "squares" and not board.next_key.isEnabled()
    draw(board, (100, 200), (300, 200))
    board.leave()
    assert len(list(folder.glob("*.json"))) == 2
    again = new_board(folder)
    assert again.count.words == "3 / 3" and not again.book.now.items
    again.back_key.click()
    again.back_key.click()
    assert len(again.book.now.items) == 1 and ink_at(again, 200, 100) == "#111827"
    again.clear_key.click()
    again.leave()
    assert len(list(folder.glob("*.json"))) == 1            # an empty page has no file


def test_a_damaged_page_does_not_stop_the_board():
    folder = new_folder()
    folder.mkdir(parents=True)
    (folder / "00000000000001.json").write_text("{nonsense")
    board = new_board(folder)
    board.back_key.click()
    assert not board.book.now.items
    board.leave()
    assert (folder / "00000000000001.json").read_text() == "{nonsense"


def test_two_fingers_write_at_once_and_the_bar_takes_no_ink():
    holder = QWidget()
    holder.resize(1000, 600)
    board = new_board(parent=holder, size=(1000, 600))
    holder.show()
    device = QTest.createTouchDevice()

    def touch(act):
        sequence = QTest.touchEvent(holder, device)
        act(sequence)
        sequence.commit()
        app.processEvents()

    touch(lambda t: (t.press(1, QPoint(100, 100), holder), t.press(2, QPoint(500, 100), holder)))
    assert len(board.lines) == 2
    for k in range(1, 20):
        touch(lambda t: (t.move(1, QPoint(100 + k * 6, 100), holder), t.move(2, QPoint(500 + k * 6, 100), holder)))
    touch(lambda t: (t.release(1, QPoint(214, 100), holder), t.release(2, QPoint(614, 100), holder)))
    assert len(board.book.now.items) == 2 and not board.busy()
    red = board.bar.geometry().topLeft() + board.dyes[1].geometry().center()
    touch(lambda t: t.press(3, red, holder))
    touch(lambda t: t.release(3, red, holder))
    assert board.ink == 1 and len(board.book.now.items) == 2


def test_pages_become_slides():
    board = new_board(size=(960, 720))          # a 4:3 screen has room above and below the slide
    draw(board, (100, 20), (300, 700))
    board.look(lines="lines")
    slide = pages.as_slide(board.book.now)
    item = slide["items"][0]
    assert 0 <= item["y"] and item["y"] + item["h"] <= pages.TALL and "ink" not in item and slide["background_image"]
    from app.widgets.canvas import SlideCanvas
    canvas = SlideCanvas()
    canvas.resize(960, 540)
    canvas.background, canvas.background_image, canvas.items = slide["background"], slide["background_image"], slide["items"]
    ink = canvas.grab().toImage().pixelColor(round(item["x"] + item["w"] / 2), round(item["y"] + item["h"] / 2))
    assert ink.lightness() < 90


def test_every_language_has_the_words():
    from app.core import APP_DIR
    keys = {line.split("\t")[0] for line in (APP_DIR / "assets" / "ui_languages.tsv").read_text(encoding="utf-8-sig").splitlines()}
    assert {"Whiteboard", "Pen", "Highlighter", "Eraser", "Color", "Thickness", "Undo", "Redo", "Clear page",
            "Paper", "Previous page", "Next page", "New page", "Turn into slides", "Close", "Plain", "Squared", "Lined",
            "White", "Black", "Green"} <= keys


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
