"""The owner's rule: every frame is whole on all four sides, at rest, under the pointer and while typing.

Run: python tests/test_borders.py
"""
import os
import re
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import (QApplication, QComboBox, QDoubleSpinBox, QInputDialog, QLineEdit, QListWidget,
                               QPlainTextEdit, QSpinBox, QTextEdit, QVBoxLayout, QWidget)

app = QApplication.instance() or QApplication([])
FIELDS = (QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox, QListWidget)


def edges(widget):
    """The colour of the outermost line on each side, at three places clear of the corners."""
    top = widget.window()
    image, at = top.grab().toImage(), widget.mapTo(top, QPoint(0, 0))
    w, h = widget.width(), widget.height()
    found = {}
    for part in (.3, .5, .7):
        x, y = int(w * part), int(h * part)
        for side, (px, py) in {"top": (x, 0), "bottom": (x, h - 1), "left": (0, y), "right": (w - 1, y)}.items():
            found[side, part] = image.pixelColor(at.x() + px, at.y() + py).name()
    return found


def whole(widget, accent, name):
    """One colour all the way round in every state, and the accent all the way round while typing."""
    for state in ("rest", "hover", "focus"):
        widget.setAttribute(Qt.WidgetAttribute.WA_UnderMouse, state == "hover")
        widget.setFocus() if state == "focus" else widget.clearFocus()
        app.processEvents()
        seen = edges(widget)
        assert len(set(seen.values())) == 1, (name, type(widget).__name__, state, seen)
        if state == "focus" and accent:
            assert set(seen.values()) == {accent.lower()}, (name, type(widget).__name__, seen)


def shown(host):
    host.show()
    host.activateWindow()
    app.processEvents()
    return host


def test_every_field_of_the_app_windows():
    from app.design import DARK, LIGHT
    from app.widgets.tool_parts import tool_style
    for colours in (dict(DARK, light=False), dict(LIGHT, light=True)):
        host = QWidget()
        host.setStyleSheet(tool_style(colours))
        column = QVBoxLayout(host)
        made = [kind() for kind in FIELDS]
        for field in made:
            column.addWidget(field)
        shown(host)
        for field in made:
            whole(field, None if isinstance(field, QListWidget) else colours["accent"], "window")
        host.close()


def test_every_field_of_the_message_cards():
    from app.import_dialogs import colors_for
    from app.message_style import _style_sheet
    host = QWidget()
    colours = colors_for(host)
    host.setStyleSheet(_style_sheet(colours))
    column = QVBoxLayout(host)
    made = [kind() for kind in FIELDS if kind not in (QListWidget, QTextEdit)]
    for field in made:
        column.addWidget(field)
    shown(host)
    for field in made:
        whole(field, colours["accent_hi"], "card")
    host.close()


def test_a_box_that_asks_is_dressed_too():
    from app.message_style import install_message_cards
    install_message_cards()
    box = QInputDialog()
    box.setWindowTitle("Name")
    shown(box)
    assert box.property("shineCard") and "border-radius" in box.styleSheet()
    assert box.findChild(QWidget, "cardBoxTitle") is not None
    box.close()


def test_all_text_fields():
    from app.widgets import all_text_parts as parts
    source = (ROOT / "app/widgets/all_text_parts.py").read_text(encoding="utf-8")
    assert "border-left-color" not in source, "a field marked on one side only"
    host = QWidget()
    colours = parts.view_colors(False)
    host.setStyleSheet(parts.view_style(colours))
    column = QVBoxLayout(host)
    field = parts.TextField(("a", "text"), "Words")
    column.addWidget(field)
    column.addWidget(QLineEdit())
    shown(host)
    whole(field, colours["accent"], "all text")
    host.close()


def test_the_desks_keys_are_even_to_their_edges():
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QImage, QPainter
    from app.widgets.live_keys import SHADE_ROOM, paint_key
    for light in (True, False):
        for main in (True, False):
            for state in ("rest", "over", "down"):
                image = QImage(120, 40, QImage.Format.Format_ARGB32)
                image.fill(0)
                painter = QPainter(image)
                paint_key(painter, QRectF(0, 0, 120, 40), light, state, main)
                painter.end()
                foot = 39 - SHADE_ROOM
                seen = {image.pixelColor(x, y).name() for x, y in ((60, 0), (60, foot), (0, 18), (119, 18), (60, 18))}
                assert len(seen) == 1, (light, main, state, seen)


def test_no_field_wears_a_line_on_one_side():
    """No style may give an input a line on one side only, or style a list box and leave its key to Windows."""
    one_side = re.compile(r"Q(?:LineEdit|TextEdit|PlainTextEdit|SpinBox|DoubleSpinBox|ComboBox)(?:#\w+)?(?::\w+)?\s*\{\{?"
                          r"[^}]*border-(?:top|right|bottom|left)(?:-color|-width)?\s*:", re.S)
    for folder in ("app", "shineup_pro"):
        for path in (ROOT / folder).rglob("*.py"):
            if "tests" in path.parts:
                continue
            text = path.read_text(encoding="utf-8")
            assert not one_side.search(text), (path.name, one_side.search(text).group(0)[:120])
            if re.search(r"QComboBox[^{;]*\{\{[^}]*border: ?1px", text):
                assert "::drop-down" in text, path.name


if __name__ == "__main__":
    for name, check in list(globals().items()):
        if name.startswith("test_"):
            check()
            print("ok", name)
    print("borders ok")
    sys.stdout.flush()
    os._exit(0)
