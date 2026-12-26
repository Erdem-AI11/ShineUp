"""The value bars and the layers' list.  Run: python tests/test_value_bar.py, or pytest."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QListWidgetItem  # noqa: E402

app = QApplication.instance() or QApplication([])
from app.widgets.panels import LayerList  # noqa: E402
from app.widgets.value_bar import ValueBar  # noqa: E402


def bar(low=0, high=100, value=0):
    made = ValueBar(light=True)
    made.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    made.setRange(low, high)
    made.setValue(value)
    made.resize(206, 24)
    made.show()
    return made


def test_a_press_takes_the_value_there_and_a_drag_goes_on():
    one, told = bar(), []
    one.valueChanged.connect(lambda value: told.append(value))
    one.sliderMoved.connect(lambda value: told.append(("moved", value)))
    one.sliderReleased.connect(lambda: told.append("released"))
    QTest.mousePress(one, Qt.MouseButton.LeftButton, pos=QPoint(103, 12))
    assert one.value() == 50 and one.isSliderDown() and ("moved", 50) in told
    QTest.mouseMove(one, QPoint(400, 12))
    assert one.value() == 100
    QTest.mouseRelease(one, Qt.MouseButton.LeftButton, pos=QPoint(-9, 12))
    assert not one.isSliderDown() and told[-1] == "released"
    QTest.keyClick(one, Qt.Key.Key_Left)
    assert one.value() == 99
    QTest.mouseClick(one, Qt.MouseButton.RightButton, pos=QPoint(10, 12))
    assert one.value() == 99
    one.setEnabled(False)
    QTest.mouseClick(one, Qt.MouseButton.LeftButton, pos=QPoint(10, 12))
    assert one.value() == 99


def test_every_value_has_its_place():
    for low, high in ((0, 100), (-180, 180), (1, 9), (0, 0)):
        one = bar(low, high)
        for value in range(low, high + 1):
            if one.width() > high - low:
                assert one.value_at(one.place(value)) == value


def test_a_bar_with_two_ways_fills_from_its_zero():
    def lit(one):
        picture = one.grab().toImage()
        return [x for x in range(picture.width()) if QColor(picture.pixel(x, 12)).name() == "#ea3d14"]
    assert not lit(bar(-100, 100, 0)) and not lit(bar(0, 100, 0))
    left, right, usual = lit(bar(-100, 100, -50)), lit(bar(-100, 100, 50)), lit(bar(0, 100, 50))
    assert min(left) > 50 and max(left) <= 103 and min(right) >= 102 and max(right) < 155
    assert min(usual) <= 3 and max(usual) < 103


def test_the_eye_at_the_end_hides_and_the_rest_chooses():
    layers, told = LayerList(), []
    layers.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    layers.resize(240, 200)
    picture = QImage(64, 36, QImage.Format.Format_ARGB32_Premultiplied)
    picture.fill(QColor("#00aa00"))
    for number in range(3):
        row = QListWidgetItem("Rocket " * 9)
        row.setData(Qt.ItemDataRole.UserRole, number + 7)
        row.setData(LayerList.PICTURE, picture)
        row.setData(LayerList.HIDDEN, number == 1)
        row.setData(LayerList.LOCKED, number == 2)
        layers.addItem(row)
    layers.visibilityRequested.connect(told.append)
    layers.show()
    box = layers.visualItemRect(layers.item(1))
    QTest.mouseClick(layers.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(box.right() - 12, box.center().y()))
    assert told == [8] and layers.currentRow() != 1
    QTest.mouseClick(layers.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(box.left() + 12, box.center().y()))
    assert told == [8] and layers.currentRow() == 1
    assert not layers.grab().isNull()


def test_a_model_has_no_soft_edges():
    from app.graphics import soft_edge_amount
    assert soft_edge_amount({"soft_edge": 40}) == 40 and soft_edge_amount({"soft_edge": 40, "model": {"name": "Rocket"}}) == 0


if __name__ == "__main__":
    for name, check in list(globals().items()):
        if name.startswith("test_"):
            check()
            print("ok", name)
