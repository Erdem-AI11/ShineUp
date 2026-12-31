"""The app's own drop-down list and number boxes (app/widgets/choice_box.py).

Run: python tests/test_choice_box.py
"""
import os
import re
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

app = QApplication.instance() or QApplication([])
from app.design import DARK, LIGHT  # noqa: E402
from app.widgets.choice_box import SIGN, ChoiceBox, DecimalBox, NumberBox  # noqa: E402

LEFT, NO = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier


class Host(QWidget):
    def __init__(self, *boxes, light=True):
        super().__init__()
        self._theme_is_light = light
        self.setStyleSheet("QWidget {background:#808080;} QSpinBox,QDoubleSpinBox,QComboBox {border:3px solid red;color:blue;}")
        column = QVBoxLayout(self)
        for box in boxes:
            column.addWidget(box)
        self.resize(240, 60 * len(boxes))
        self.show()
        QTest.qWait(30)


def press(box, way, times=1):
    for _ in range(times):
        QTest.mouseClick(box, LEFT, NO, QPoint(SIGN // 2 if way < 0 else box.width() - SIGN // 2, box.height() // 2))


def test_minus_and_plus():
    box, seen = NumberBox(), []
    box.setRange(0, 5)
    box.setSuffix(" px")
    host = Host(box)
    box.valueChanged.connect(seen.append)
    press(box, 1, 7)
    assert seen == [1, 2, 3, 4, 5] and box.value() == 5 and not box.can(1) and box.can(-1)
    press(box, -1, 2)
    assert box.value() == 3 and not box.lineEdit().hasSelectedText()
    box.setEnabled(False)
    press(box, 1)
    assert box.value() == 3
    host.close()


def test_a_held_sign_goes_on_and_stops():
    box = NumberBox()
    box.setRange(0, 1000)
    host = Host(box)
    at = QPoint(box.width() - 5, 10)
    QTest.mousePress(box, LEFT, NO, at)
    QTest.qWait(800)
    QTest.mouseRelease(box, LEFT, NO, at)
    value = box.value()
    QTest.qWait(250)
    assert value > 3 and box.value() == value
    QTest.mousePress(box, LEFT, NO, at)                     # hidden while it is held
    host.hide()
    assert not box.ticker.isActive()
    host.close()


def test_a_number_is_typed_and_turns_round():
    box = DecimalBox()
    box.setDecimals(1)
    box.setRange(0, 20)
    turn = NumberBox()
    turn.setRange(0, 359)
    turn.setWrapping(True)
    host = Host(box, turn)
    box.setFocus()
    box.selectAll()
    QTest.keyClicks(box, box.locale().toString(2.5, "f", 1))
    QTest.keyClick(box, Qt.Key.Key_Return)
    assert box.value() == 2.5
    press(turn, -1)
    assert turn.value() == 359
    line = turn.lineEdit().geometry()
    assert line.left() == SIGN and line.right() == turn.width() - SIGN - 1
    host.close()


def test_the_field_is_whole_and_wears_the_theme():
    for light, c in ((True, LIGHT), (False, DARK)):
        box, number = ChoiceBox(), NumberBox()
        box.addItems(["a", "b"])
        host = Host(box, number, light=light)
        host.activateWindow()
        host.setFocus()
        QTest.qWait(30)
        for one in (box, number):
            image = one.grab().toImage()
            w, h = image.width(), image.height()
            sides = {image.pixelColor(x, y).name() for x, y in ((w // 2, 0), (w // 2, h - 1), (0, h // 2), (w - 1, h // 2))}
            assert sides == {c["field"]}, (type(one).__name__, light, sides)
            one.setFocus(Qt.FocusReason.TabFocusReason)
            QTest.qWait(30)
            image = one.grab().toImage()
            sides = {image.pixelColor(x, y).name() for x, y in ((w // 2, 0), (w // 2, h - 1), (0, h // 2), (w - 1, h // 2))}
            assert sides == {c["accent"]}, (type(one).__name__, light, sides)
        host.close()


def test_a_list_is_opened_and_chosen_from():
    box, chosen = ChoiceBox(), []
    box.addItems(["one", "two", "a much longer name than the field is wide, for all of it to be read"])
    host = Host(box)
    box.setFixedWidth(110)
    QTest.qWait(20)
    box.activated.connect(chosen.append)
    box.showPopup()
    QTest.qWait(30)
    view = box.view()
    assert view.isVisible() and view.viewport().height() == 3 * 34 and box.card.width() > box.width()
    assert view.verticalScrollBar().maximum() == 0
    QTest.qWait(QApplication.doubleClickInterval() + 50)       # Qt lets the press that opened it go by
    QTest.mouseClick(view.viewport(), LEFT, NO, view.visualRect(box.model().index(1, 0)).center())
    assert chosen == [1] and box.currentText() == "two" and not view.isVisible()
    box.showPopup()
    QTest.keyClick(view, Qt.Key.Key_Up)
    QTest.keyClick(view, Qt.Key.Key_Return)
    assert box.currentIndex() == 0 and not view.isVisible()
    box.showPopup()
    QTest.keyClick(view, Qt.Key.Key_Escape)
    assert box.currentIndex() == 0 and not view.isVisible()
    host.close()


def test_a_long_list_stays_on_the_screen():
    box = ChoiceBox()
    box.addItems([str(n) for n in range(80)])
    host = Host(box)
    room = host.screen().availableGeometry()
    for y in (0, room.bottom() - 60):
        host.move(0, y)
        box.setCurrentIndex(60)
        box.showPopup()
        QTest.qWait(30)
        card = box.surface().toRect().translated(box.card.pos())
        assert card.top() >= room.top() and card.bottom() <= room.bottom() and card.height() < 11 * 34, (y, card)
        assert box.view().viewport().rect().intersects(box.view().visualRect(box.model().index(60, 0)))
        box.hidePopup()
    host.close()


def test_no_other_list_or_number_box_is_in_the_app():
    for path in (ROOT / "app").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if path.name != "choice_box.py":
            assert not re.search(r"\bQ(ComboBox|SpinBox|DoubleSpinBox|FontComboBox)\((?!\))|(?<!\w)Q(ComboBox|SpinBox|DoubleSpinBox)\(\)", text), path.name


if __name__ == "__main__":
    for name, check in list(globals().items()):
        if name.startswith("test_"):
            check()
            print("ok", name)
    sys.stdout.flush()
    os._exit(0)
