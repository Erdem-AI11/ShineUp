"""The slide changes: each starts with the old slide and ends with the new one, PowerPoint and back, the picture grid."""
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QEvent, QRectF                                  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter                         # noqa: E402
from PySide6.QtTest import QTest                                           # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget                        # noqa: E402

app = QApplication([])
from app.core import presentation_menu                                     # noqa: E402
from app.graphics import TRANSITIONS, paint_transition, transition_timing  # noqa: E402
from app.slide_changes import NAMES                                        # noqa: E402


def slide(colour, size):
    image = QImage(*size, QImage.Format.Format_RGB32)
    image.fill(QColor(colour))
    return image


def test_from_the_old_slide_to_the_new_one():
    assert len(NAMES) == 17 and len(TRANSITIONS) == 31
    for size in ((960, 540), (541, 959), (1027, 577)):
        old, new = slide("#204060", size), slide("#e05020", size)
        for style in NAMES:
            before = None
            for step in range(11):
                frame = new.copy()
                painter = QPainter(frame)
                paint_transition(painter, style, step / 10, old, new, QRectF(frame.rect()))
                painter.end()
                share = sum(frame.pixel(x * size[0] // 40 + 3, y * size[1] // 24 + 3) == new.pixel(0, 0) for x in range(40) for y in range(24)) / 960
                if step == 0:
                    assert share == 0, (style, size, share)
                if step == 10 and style != "card":
                    assert frame == new, (style, size)
                if style not in ("black", "card"):
                    assert before is None or share >= before - .001, (style, size, step)       # it never goes back
                before = share
            assert 300 <= transition_timing(style)[0] <= 1000


def test_powerpoint():
    import shine_export
    import shine_import
    from pptx import Presentation
    deck = Presentation()
    for style in TRANSITIONS:
        shine_export._set_transition(deck.slides.add_slide(deck.slide_layouts[6]), style)
    path = Path(tempfile.mkdtemp()) / "t.pptx"
    deck.save(path)
    for style, page in zip(TRANSITIONS, Presentation(path).slides):
        assert shine_import.read_transition(page._element) == {"none": None, "map": "zoom"}.get(style, style), style


def test_grid():
    from app.widgets.transition_picker import add_transition_grid
    host, picked = QWidget(), []
    menu = presentation_menu(host)
    grid = add_transition_grid(menu, picked.append, lambda: "circle")
    assert set(grid.tiles) == set(TRANSITIONS) and grid.tiles["circle"].isChecked()
    app.sendEvent(grid.tiles["blinds"], QEvent(QEvent.Type.Enter))
    first = grid.tiles["blinds"].icon().cacheKey()
    QTest.qWait(120)
    assert grid.clock.isActive() and grid.tiles["blinds"].icon().cacheKey() != first
    app.sendEvent(grid.tiles["blinds"], QEvent(QEvent.Type.Leave))
    assert not grid.clock.isActive()
    grid.tiles["wipe"].click()
    assert picked == ["wipe"]


for name, test in list(globals().items()):
    if name.startswith("test_"):
        test()
        print("ok", name, flush=True)
os._exit(0)
