"""Handwritten formulas: what Windows answers becomes a formula, and the pad's readings take their place in the field."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QObject, QPointF, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

application = QApplication.instance() or QApplication([])
from app import formula, ink_math  # noqa: E402

M = '<m:math xmlns:m="http://www.w3.org/1998/Math/MathML">{}</m:math>'
for inside, want in (
        ("<m:mi>x</m:mi><m:mo>+</m:mo><m:mn>1</m:mn>", "x+1"),
        ("<m:mfrac><m:mrow><m:mi>x</m:mi><m:mo>-</m:mo><m:mn>1</m:mn></m:mrow><m:mn>2</m:mn></m:mfrac>", r"\frac{x−1}{2}"),
        ("<m:msup><m:mi>x</m:mi><m:mn>2</m:mn></m:msup>", "x^{2}"),
        ("<m:msqrt><m:mi>x</m:mi><m:mo>+</m:mo><m:mn>1</m:mn></m:msqrt>", r"\sqrt{x+1}"),
        ("<m:mroot><m:mi>x</m:mi><m:mn>3</m:mn></m:mroot>", r"\sqrt[3]{x}"),
        ("<m:munderover><m:mo>∑</m:mo><m:mn>1</m:mn><m:mi>n</m:mi></m:munderover>", "∑_{1}^{n}"),
        ("<m:mi>sin</m:mi><m:mi>x</m:mi><m:mo>ⅆ</m:mo>", r"\sin xd"),
        ("<m:mtable><m:mtr><m:mtd><m:mn>1</m:mn></m:mtd><m:mtd><m:mn>2</m:mn></m:mtd></m:mtr></m:mtable>", r"\begin{matrix}1 & 2\end{matrix}")):
    got = ink_math.from_mathml(M.format(inside))
    assert got == want, (got, want)
    assert not formula.empty(got)

from app.widgets.formula_edit import FormulaWindow  # noqa: E402

ink_math._there = True


class Fake(QObject):
    found = Signal(str)
    waiting = False

    def __init__(self, _owner=None):
        super().__init__()

    def read(self, strokes):
        self.found.emit({1: "x", 2: "x^{2}"}.get(len(strokes), "7"))

    def close(self):
        self.closed = True


ink_math.Recogniser = Fake
home = QWidget()
window = FormulaWindow(home, "a+")
pad = window.pad


def stroke():
    pad.down(QPointF(10, 10))
    pad.move(QPointF(30, 40))
    pad.up()
    pad.ask()


stroke()
assert window.field.text() == formula.tidy("a+x")
stroke()
assert window.field.text() == formula.tidy("a+x^{2}")
pad.undo()
pad.ask()
assert window.field.text() == formula.tidy("a+x")
window.field.type("=")                      # by hand: the reading stays and the pad is empty again
assert not pad.strokes and window.field.text() == formula.tidy("a+x=")
stroke()
assert window.field.text() == formula.tidy("a+x=x")
pad.clear()
assert window.field.text() == formula.tidy("a+x=") and not pad.strokes
window.reject()
assert pad.recogniser.closed
print("ok")
