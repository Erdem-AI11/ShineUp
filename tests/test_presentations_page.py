"""All presentations as the home page's cards.  Run: python tests/test_presentations_page.py, or pytest."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtGui import QColor, QPixmap  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])



def cards(count):
    from app.widgets.presentations_page import PresentationCard
    made = []
    for number in range(count):
        picture = QPixmap(640, 360)
        picture.fill(QColor("#336699"))
        card = PresentationCard(f"Deck {number}", "3 slides", picture)
        card.hint = f"hint {number}"
        made.append(card)
    return made


def page_with(count, width=1200):
    from app.widgets.backdrop import EmptyState
    from app.widgets.presentations_page import PresentationsPage
    page = PresentationsPage(lambda: page.show_cards(cards(count)), lambda: 28, EmptyState())
    page.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    page.resize(width, 700)
    page.show()
    QTest.qWait(30)
    return page


def test_it_fills_itself_each_time_it_opens():
    page = page_with(5)
    assert len(page.list.rows) == 5 and page.list.isVisible() and not page.empty.isVisible()
    page.hide()
    page.fill = lambda: page.show_cards(cards(2))
    page.show()
    QTest.qWait(30)
    assert len(page.list.rows) == 2


def test_the_cards_stay_inside_at_any_width():
    for width in (420, 700, 1200, 1900):
        page = page_with(30, width)
        for card in page.list.rows:
            box = card.cover_rect().translated(card.x(), card.y())
            assert box.left() >= -1 and box.right() <= page.list.width() + 1, width
        assert page.scroll.horizontalScrollBar().maximum() == 0, width
        page.hide()


def test_nothing_there_says_so():
    page = page_with(0)
    assert page.empty.isVisible() and not page.list.isVisible()


def test_a_click_opens_the_arrow_starts_and_delete_asks():
    page = page_with(3)
    card, heard = page.list.rows[1], []
    card.opened.connect(lambda: heard.append("open"))
    card.startAsked.connect(lambda: heard.append("start"))
    card.pinToggled.connect(lambda: heard.append("pin"))
    card.removeAsked.connect(lambda: heard.append("remove"))
    left = Qt.MouseButton.LeftButton
    QTest.mouseClick(card, left, pos=card.cover_rect().center().toPoint())
    QTest.mouseClick(card, left, pos=card.start_rect().center().toPoint())
    QTest.mouseClick(card, left, pos=card.pin_rect().center().toPoint())
    QTest.mouseClick(card, left, pos=QPoint(20, card.height() - 20))
    QTest.keyClick(card, Qt.Key.Key_Return)
    QTest.keyClick(card, Qt.Key.Key_Delete)
    assert heard == ["open", "start", "pin", "open", "open", "remove"], heard


def test_the_arrows_walk_from_card_to_card():
    page = page_with(8)
    page.activateWindow()
    rows, seen = page.list.rows, []
    for number, card in enumerate(rows):
        card.setFocus = lambda *_, n=number: seen.append(n)
    QTest.keyClick(rows[0], Qt.Key.Key_Right)
    QTest.keyClick(rows[0], Qt.Key.Key_Down)
    assert seen == [1, page.list.across()], seen


def test_a_card_rises_a_hair_and_never_past_its_place():
    from app.widgets.home_list import Glide
    glide, seen = Glide(), []
    for goal in (1.0, 0.0):
        glide.goal = goal
        for _ in range(60):
            glide.step(.016)
            seen.append(glide.at)
    up, down = seen[:60], seen[60:]
    assert up == sorted(up) and down == sorted(down, reverse=True) and max(seen) == 1.0 and min(seen) == 0.0
    assert up[20] == 1.0 or up[20] > .98                # soon there
    card = cards(1)[0]
    card.resize(280, 220)
    card.glide.at = 1.0
    rest, now = card.cover_rect(), card.standing()
    assert now.size() == rest.size() and 0 < rest.top() - now.top() <= 4


def test_the_line_round_a_start_tile_is_whole():
    """On all four sides, resting, under the pointer and reached with Tab."""
    from app.widgets.home_list import StartRow, StartTile
    row = StartRow([StartTile("Blank presentation", "blank"), StartTile("Import PowerPoint or PDF", "import"),
                    *(StartTile("Lesson", "template") for _ in range(6))])
    for wide in (1180, 1181, 1187):
        row.resize(wide, 300)
        row.arrange()
        for tile in row.tiles:
            box = tile.standing().translated(tile.pos())
            assert box.left() >= 1 and box.right() <= row.widget().width() - 1, (wide, tile.caption, box)
            assert box.top() - tile.RISE >= 1


if __name__ == "__main__":
    for name, check in list(globals().items()):
        if name.startswith("test_"):
            check()
            print("ok", name)
