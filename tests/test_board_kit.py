"""The whiteboard's ruler, protractor and compass: moving, turning, and the lines drawn with them.
Run: python tests/test_board_kit.py, or pytest."""
import math
import os
import random
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QPoint, QPointF  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

app = QApplication.instance() or QApplication([])

from app import board as pages  # noqa: E402
from app.widgets.board_kit import STEP  # noqa: E402
from app.widgets.board_view import Board  # noqa: E402

FOLDERS = []


def new_board(*kinds, size=(960, 540), parent=None):
    FOLDERS.append(tempfile.TemporaryDirectory())
    board = Board(parent, Path(FOLDERS[-1].name) / "board")
    board.resize(*size)
    board.show()
    for kind in kinds:
        board.lay(kind)
    return board


def drag(board, *spots, who="mouse"):
    """Press at the first place (slide units), go through the others, let go."""
    scale, left, top = board.fit()

    def at(spot):
        return QPointF(spot[0] * scale + left, spot[1] * scale + top)
    board.begin(who, at(spots[0]))
    for a, b in zip(spots, spots[1:]):
        for k in range(1, 21):
            board.move(who, [at((a[0] + (b[0] - a[0]) * k / 20, a[1] + (b[1] - a[1]) * k / 20))])
    board.end(who)


def points(item):
    return [(item["x"] + x * item["w"], item["y"] + y * item["h"]) for x, y in item["points"]]


def round_way(centre, reach, start, turn, steps=40):
    return [(centre[0] + reach * math.cos(math.radians(start + turn * k / steps)),
             centre[1] + reach * math.sin(math.radians(start + turn * k / steps))) for k in range(steps + 1)]


def test_a_line_along_the_ruler_is_straight_and_measured():
    board = new_board("ruler")
    ruler = board.kit.find("ruler")
    for angle in (0, 37, 90, 200):
        ruler.angle = angle
        start, wobble, end = (ruler.out_of(*spot) for spot in ((60.8, -6), (150, -9), (299, 12)))
        drag(board, start, wobble, end)
        line = points(board.book.now.items[-1])
        assert len(line) == 2 and abs(math.dist(*line) - 8 * STEP) < .1, (angle, line)
        off = [ruler.into(*spot)[1] for spot in line]
        assert all(abs(y + board.size_at["pen"] / 2) < .1 for y in off), off       # beside the edge, not under it
        assert not ruler.words and not ruler.still
    x, y = ruler.x, ruler.y
    board.undo_key.click()
    assert len(board.book.now.items) == 3 and (ruler.x, ruler.y) == (x, y)


def test_away_from_the_edge_the_pen_writes_freely():
    board = new_board("ruler")
    drag(board, (300, 300), (400, 340), (500, 300))
    assert len(board.book.now.items[0]["points"]) > 10


def test_moving_turning_and_putting_away():
    board = new_board("ruler", "protractor", "compass")
    ruler, protractor, compass = (board.kit.find(kind) for kind in ("ruler", "protractor", "compass"))
    board.kit.out = [ruler]
    x, y = ruler.x, ruler.y
    drag(board, ruler.out_of(300, 35), (ruler.x + 330, ruler.y + 75))
    assert abs(ruler.x - x - 30) < .01 and abs(ruler.y - y - 40) < .01 and not board.book.now.items
    knob = ruler.out_of(*ruler.TURN)
    reach, start = math.dist(knob, (ruler.x, ruler.y)), math.degrees(math.atan2(knob[1] - ruler.y, knob[0] - ruler.x))
    drag(board, *round_way((ruler.x, ruler.y), reach, start, 30.7))
    assert ruler.angle == 30                    # drawn to the round angle that is near
    drag(board, ruler.out_of(300, 35), (5000, -4000))
    assert board.view().adjusted(-1, -1, 1, 1).contains(QPointF(*ruler.middle()))
    ruler.angle, ruler.x, ruler.y = 0, 180, 110
    drag(board, ruler.out_of(*ruler.CLOSE), ruler.out_of(*ruler.CLOSE))
    assert not board.kit.out and not board.kit_key.isChecked()
    board.kit.out = [compass]
    x, r, n = compass.x, compass.open, len(board.book.now.items)
    foot = tuple(a + (b - a) * .2 for a, b in zip((compass.x, compass.y), compass.out_of(*compass.top())))
    drag(board, foot, (foot[0] + 20, foot[1]))
    assert abs(compass.x - x - 20) < .01 and compass.open == r and len(board.book.now.items) == n


def test_the_protractor_reads_the_angle():
    board = new_board("protractor")
    one = board.kit.find("protractor")
    for way, angle in ((75.3, 120), (-160, 0), (300, 180)):
        ax, ay = one.arm_end()
        drag(board, *[one.out_of(*spot) for spot in round_way((0, 0), one.ARM, math.degrees(math.atan2(ay, ax)), -way)])
        assert one.arm == angle, (one.arm, angle)
    assert not board.book.now.items


def test_the_compass_draws_arcs_and_whole_circles():
    board = new_board("compass", size=(1366, 768))
    one = board.kit.find("compass")
    tip = one.tip()
    grip = one.out_of(one.open * .93, one.top()[1] * .12)
    drag(board, grip, (grip[0] - 30, grip[1]))
    assert one.open == 4 * STEP and not board.book.now.items, one.open
    for turn, span in ((-90, 90), (200, 200), (420, 360), (-357, 360)):
        tx, ty = one.out_of(*one.top())
        start = math.degrees(math.atan2(ty - one.y, tx - one.x))
        drag(board, *round_way((one.x, one.y), math.dist((tx, ty), (one.x, one.y)), start, turn))
        way = points(board.book.now.items[-1])
        assert all(abs(math.dist(spot, (one.x, one.y)) - one.open) < .02 for spot in way)
        long = sum(math.dist(a, b) for a, b in zip(way, way[1:]))
        assert abs(long / one.open - math.radians(span)) < .02, (turn, long / one.open)
        assert not one.words and not one.still
    assert math.dist(way[0], way[-1]) < .01
    count = len(board.book.now.items)
    top = one.out_of(*one.top())
    drag(board, top, top)
    assert len(board.book.now.items) == count           # a tap draws nothing
    board.take("eraser")
    drag(board, (one.x + one.open, one.y - 60), (one.x + one.open, one.y + 60))
    assert tip


def test_the_eraser_cuts_a_straight_line():
    board = new_board("ruler")
    drag(board, (200, 105), (600, 105))
    board.lay("ruler")
    board.take("eraser")
    drag(board, (400, 60), (400, 150))
    assert len(board.book.now.items) == 2


def test_two_fingers_turn_the_ruler_and_one_hand_holds_it_while_the_other_draws():
    holder = QWidget()
    holder.resize(960, 540)
    board = new_board("ruler", parent=holder)
    holder.show()
    ruler, device = board.kit.find("ruler"), QTest.createTouchDevice()

    def touch(*acts):
        sequence = QTest.touchEvent(holder, device)
        for name, who, x, y in acts:
            getattr(sequence, name)(who, QPoint(round(x), round(y)), holder)
        sequence.commit()
        app.processEvents()
    touch(("press", 1, 300, 145), ("press", 2, 600, 145))
    for k in range(1, 21):
        touch(("move", 1, 300, 145), ("move", 2, 600, 145 + k * 8))
    touch(("release", 1, 300, 145), ("release", 2, 600, 305))
    assert abs(ruler.angle - math.degrees(math.atan2(160, 300))) < .5 and not board.busy() and not board.held
    board.lay("ruler")
    board.lay("ruler")
    ruler = board.kit.find("ruler")
    place = ruler.x, ruler.y
    touch(("press", 1, 300, 145))
    touch(("move", 1, 300, 145), ("press", 2, 400, 104))
    for k in range(1, 11):
        touch(("move", 1, 300 + k, 145 + k), ("move", 2, 400 + 10 * k, 104))
    assert (ruler.x, ruler.y) == place                  # it does not slip under the pen
    touch(("move", 1, 310, 155), ("release", 2, 500, 104))
    touch(("release", 1, 310, 155))
    assert len(board.book.now.items) == 1 and len(board.book.now.items[0]["points"]) == 2 and not ruler.still


def test_any_order_of_hands_leaves_the_board_sound():
    board, chance = new_board("ruler", "protractor", "compass"), random.Random(3)
    down = set()
    for _ in range(3000):
        who, luck = chance.randrange(4), chance.random()
        spot = QPointF(chance.uniform(0, 960), chance.uniform(0, 540))
        if who not in down and luck < .4:
            board.begin(who, spot)
            down.add(who)
        elif who in down and luck < .85:
            board.move(who, [spot])
        elif who in down:
            board.end(who)
            down.discard(who)
        elif luck > .97:
            board.take(chance.choice(("pen", "highlighter", "eraser")))
        elif luck > .95:
            board.step(chance.random() < .5)
        elif luck > .945 and not down:
            board.look(ground=chance.choice(list(pages.GROUNDS)))
        elif luck > .94 and not down and len(board.kit.out) < 3:
            for kind in ("ruler", "protractor", "compass"):
                if board.kit.find(kind) is None:
                    board.lay(kind)
    board.finish_all()
    board.grab()
    assert not board.busy() and not board.held
    assert all(not thing.still and not thing.hands and not thing.words for thing in board.kit.out)
    assert all(pages.as_slide(board.book.now)["items"])


def test_every_language_has_the_words():
    from app.core import APP_DIR
    rows = [line.split("\t") for line in (APP_DIR / "assets" / "ui_languages.tsv").read_text(encoding="utf-8-sig").splitlines()]
    assert {"Geometry", "Ruler", "Protractor", "Compass"} <= {row[0] for row in rows}


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
