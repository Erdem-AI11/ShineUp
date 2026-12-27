"""What a new presentation starts from, the signature window and the drawers' place.
Run: python tests/test_create_page.py, or pytest."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QPoint, QRect, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QWidget  # noqa: E402

app = QApplication.instance() or QApplication([])


def page_with(calls, width=1200):
    from app.widgets.create_page import CreateWindow
    host = QWidget()
    host.resize(width, 700)
    page = CreateWindow(host, [(name, kind, "", lambda k=kind: calls.append(k)) for name, kind in
                       (("Blank presentation", "blank"), ("Portrait slide", "portrait"), ("Import PowerPoint or PDF", "import"))],
                      [(f"t{n}", f"Template {n}", lambda k=n: calls.append(k)) for n in range(6)])
    page.kept = host
    page.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    page.show()
    QTest.qWait(30)
    return page


def test_every_way_opens_with_a_click_and_with_enter():
    calls = []
    page = page_with(calls)
    for number in range(len(page.choices + page.template_tiles)):
        for key in (False, True):
            page = page_with(calls)
            tile = (page.choices + page.template_tiles)[number]
            if key:
                QTest.keyClick(tile, Qt.Key.Key_Return)
            else:
                QTest.mouseClick(tile, Qt.MouseButton.LeftButton, pos=QPoint(tile.width() // 2, 40))
            QTest.qWait(5)                   # the window is gone first, then it opens
    assert calls == [k for kind in ("blank", "portrait", "import", 0, 1, 2, 3, 4, 5) for k in (kind, kind)]


def test_what_is_still_to_come_opens_nothing():
    from app.widgets.create_page import CreateWindow
    host = QWidget()
    host.resize(1200, 700)
    window = CreateWindow(host, [("Blank presentation", "blank", "", lambda: None), ("Create with code", "code", "", None)], [])
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    window.show()
    tile, heard = window.choices[1], []
    tile.opened.connect(lambda: heard.append(1))
    QTest.mouseClick(tile, Qt.MouseButton.LeftButton, pos=QPoint(tile.width() // 2, 40))
    for key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
        QTest.keyClick(tile, key)
    QTest.qWait(20)
    assert not heard and window.isVisible()
    assert "Coming soon" in tile.accessibleName() or "Yakında" in tile.accessibleName()
    window.hide()


def test_no_tile_is_cut_or_lies_on_another_at_any_width():
    for width in (420, 640, 1000, 1200, 1900):
        page = page_with([], width)
        assert page.scroll.horizontalScrollBar().maximum() == 0, width
        for tiles in (page.choices, page.template_tiles):
            lines = tiles[0].parentWidget()
            boxes = [tile.standing().toRect().translated(tile.pos()) for tile in tiles]
            for n, box in enumerate(boxes):
                assert lines.rect().contains(box), (width, n, box, lines.rect())
                assert not any(box.intersects(other) for other in boxes[:n]), (width, n)
        for tile in page.template_tiles:
            assert abs(tile.wide * 9 / 16 - tile.tall) <= 1          # the whole slide, nothing cut off
        page.hide()


def test_arrows_go_down_to_the_tile_below():
    page = page_with([])
    lines = page.template_tiles[0].parentWidget()
    gone = []
    for number, tile in enumerate(page.template_tiles):
        tile.setFocus = lambda _why, n=number: gone.append(n)
    lines.step(1, 0, 1)
    lines.step(5, 0, -1)
    lines.step(5, 1, 0)                       # past the last one: nothing
    assert gone == [5, 1]


DESKS = []


class Desk(QWidget):
    """As much of the window as the drawers and the signatures need."""

    def __init__(self):
        from app.window.shape_effects import ShapeEffectsMixin, _DrawerAnchor
        super().__init__()
        DESKS.append(self)                   # one let go of while its events still run would break them
        self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        for name in ("seat_drawer", "place_drawer", "drawers", "free_drawer_room"):
            setattr(self, name, getattr(ShapeEffectsMixin, name).__get__(self))
        self.TOOLS_WIDTH = ShapeEffectsMixin.TOOLS_WIDTH
        from app.widgets.common import FrostedSidebar
        self.slide_canvas, self.tools_panel = QWidget(), FrostedSidebar()
        self.tools_panel.setFixedWidth(self.TOOLS_WIDTH)
        line = QHBoxLayout(self)
        line.addWidget(self.slide_canvas, 1)
        line.addWidget(self.tools_panel)
        self._drawer_anchor = _DrawerAnchor(self)
        self.effects_drawer = QFrame(self)
        self.effects_drawer.hide()
        self.signatures = []

    def close_effects_drawer(self):
        self.effects_drawer.hide()
        self.free_drawer_room()

    close_look_drawers = close_effects_drawer

    def load_signatures(self):
        return list(self.signatures)

    def store_signatures(self, signatures):
        self.signatures = signatures


def test_an_open_drawer_never_covers_the_slide():
    desk = Desk()
    desk.resize(1000, 640)
    desk.show()
    QTest.qWait(20)
    before = desk.slide_canvas.width()
    desk.seat_drawer(desk.effects_drawer)
    for size in ((1000, 640), (1400, 900), (800, 500)):
        desk.resize(*size)
        QTest.qWait(20)
        panel = QRect(desk.tools_panel.pos(), desk.tools_panel.size())
        assert desk.effects_drawer.geometry() == panel
        assert not desk.effects_drawer.geometry().intersects(desk.slide_canvas.geometry())
    desk.resize(1000, 640)
    desk.close_effects_drawer()
    QTest.qWait(20)
    assert desk.tools_panel.width() == desk.TOOLS_WIDTH and desk.slide_canvas.width() == before


def test_a_signature_is_saved_chosen_and_removed():
    from app.window.signatures import SignatureDialog
    desk = Desk()
    dialog = SignatureDialog(desk)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    dialog.show()
    assert not dialog.saved_scroll.isVisible() and not dialog.insert_button.isEnabled()
    dialog.set_ink("#111827")
    for _ in range(2):
        QTest.mousePress(dialog.pad, Qt.MouseButton.LeftButton, pos=QPoint(60, 90))
        for x in range(60, 260, 10):
            QTest.mouseMove(dialog.pad, QPoint(x, 90 + x % 30))
        QTest.mouseRelease(dialog.pad, Qt.MouseButton.LeftButton, pos=QPoint(260, 80))
        assert dialog.save_button.isEnabled()
        dialog.save_button.click()
    assert len(desk.signatures) == 2 and desk.signatures[0]["color"] == "#111827"
    QTest.qWait(20)
    first = dialog.saved_grid.itemAt(0).widget()
    QTest.mouseClick(first, Qt.MouseButton.LeftButton, pos=first.cross_rect().center().toPoint())
    assert len(desk.signatures) == 1 and dialog.chosen is None
    left = dialog.saved_grid.itemAt(0).widget()
    QTest.mouseClick(left, Qt.MouseButton.LeftButton, pos=QPoint(40, 60))
    assert dialog.chosen == desk.signatures[0] and not dialog.isVisible()


def test_black_ink_can_be_told_from_a_dark_window():
    from app.window.signatures import InkDot
    host = QWidget()
    host._theme_is_light = False
    dot = InkDot("#111827")
    dot.setParent(host)
    picture = dot.grab().toImage()
    ratio = picture.width() / dot.width()
    row = [picture.pixelColor(round(x * ratio), picture.height() // 2).lightness() for x in range(dot.width())]
    assert max(row) > 110


def test_the_window_closes_beside_it_and_with_escape():
    for close in (lambda p: QTest.mouseClick(p, Qt.MouseButton.LeftButton, pos=QPoint(5, 5)), lambda p: QTest.keyClick(p, Qt.Key.Key_Escape)):
        calls, gone = [], []
        page = page_with(calls)
        page.finished.connect(gone.append)
        QTest.mouseClick(page, Qt.MouseButton.LeftButton, pos=page.panel.geometry().center())
        assert not gone
        close(page)
        assert gone == [0] and not calls
        QTest.qWait(20)                      # Qt takes the closed window away; the one under it must outlive it


def test_a_page_come_back_to_is_simply_there():
    from app.widgets.home_list import StartTile, Washed
    page = Washed()
    page.settings = {"animations_enabled": True}
    tile = StartTile("Blank presentation", "blank", "", page)
    page.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    page.show()
    assert tile.arrival == 0.0               # unseen from the first picture on, not drawn and taken away again
    QTest.qWait(900)
    assert tile.arrival == 1.0
    page.hide()
    page.show()
    for _ in range(5):
        assert tile.arrival == 1.0
        QTest.qWait(10)


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
