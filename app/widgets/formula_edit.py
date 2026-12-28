"""Writing a formula by hand: the field it is typed in, and the window with the signs around it.

The field shows the formula itself. "/" makes a fraction of what stands before it, "^" and "_" go up and down, the arrow keys
walk through every place, and a sign's button puts it at the caret with its empty places open."""
from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QKeySequence, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QButtonGroup, QGridLayout, QHBoxLayout, QPushButton, QStackedWidget, QWidget

from app import formula
from app.core import localized_widget, msg
from app.design import CORNER, face, tokens
from app.formula import CLOSE, FUNCTIONS, OPEN, TYPED, Node, Row, row_of
from app.widgets.tool_parts import ToolWindow

SMALL_UP = {small: sign for sign, small in formula.UP.items() if sign != "-"}
SMALL_DOWN = {small: sign for sign, small in formula.DOWN.items() if sign != "-"}
HATS = dict(zip("âêîôûÂÊÎÔÛ", "aeiouAEIOU"))        # "^" and a letter arrive as one sign on many keyboards
TWO = {"<=": "≤", ">=": "≥", "!=": "≠", "≠=": "≠", "+−": "±", "−>": "→", "=>": "⇒"}
WORDS = {"pi": "π"}
MOST = 600                                        # letters of the string a formula may grow to


class FormulaEdit(QWidget):
    changed = Signal()
    accepted = Signal()
    LARGEST, SMALLEST, PAD = 38, 15, 14

    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_InputMethodEnabled)
        self.setCursor(Qt.CursorShape.IBeamCursor)
        self.setMinimumHeight(124)
        self.setAccessibleName(str(msg("Formula")))
        self.root = formula.read(text)
        self.row, self.at, self.anchor = self.root, len(self.root), None
        self.past, self.future = [], []
        self.lit = True
        self.blink = QTimer(self, interval=max(300, QGuiApplication.styleHints().cursorFlashTime() // 2))
        self.blink.timeout.connect(self.turn_caret)
        self.lay()

    # ----- the formula --------------------------------------------------------------------------------------
    def text(self):
        return formula.trimmed(self.root)

    def lay(self):
        size = self.LARGEST
        self.box = formula.laid(self.root, size, True)
        room, high = max(40, self.width() - 2 * self.PAD), max(30, self.height() - 2 * self.PAD)
        need = min(room / max(1, self.box.wide), high / max(1, self.box.up + self.box.down))
        if need < 1:
            size = max(self.SMALLEST, int(size * need))
            self.box = formula.laid(self.root, size, True)
        self.size = size
        self.places = {id(row): (row, x, y, gaps, up, down) for row, x, y, gaps, up, down in self.box.rows}
        # Too long even for the smallest letters: the caret stays in sight.
        x, _y, _up, _down = self.caret()
        self.shift = max(0.0, min(x - room * .8, self.box.wide - room)) if self.box.wide > room else 0.0
        self.update()

    def caret(self, row=None, at=None):
        row, at = self.row if row is None else row, self.at if at is None else at
        _row, _x, y, gaps, up, down = self.places[id(row)]
        x = gaps[min(at, len(gaps) - 1)]
        if len(row) and 0 < at < len(row) + 1 and at == len(row):
            x = gaps[-1]
        return x, y, up, down

    def corner(self):
        """Where the formula's line of writing starts in the widget."""
        return QPointF(self.PAD - self.shift, (self.height() + self.box.up - self.box.down) / 2)

    def holder(self, row):
        """(row around it, place of its node, name of the slot), or None for the formula itself."""
        def look(around):
            for n, node in enumerate(around):
                for inner in node.rows():
                    if inner is row:
                        return around, n
                    found = look(inner)
                    if found:
                        return found
            return None
        return look(self.root)

    def steps(self):
        """Every place of the caret, in the order of the arrow keys."""
        out = []

        def walk(row):
            out.append((row, 0))
            for n, node in enumerate(row):
                for inner in node.rows():
                    walk(inner)
                out.append((row, n + 1))
        walk(self.root)
        return out

    def where(self):
        """The caret as numbers, so it can be found again after a step back."""
        return next(n for n, (row, at) in enumerate(self.steps()) if row is self.row and at == self.at)

    def remember(self):
        state = formula.write(self.root), self.where()
        if not self.past or self.past[-1] != state:
            self.past = self.past[-199:] + [state]
        self.future.clear()

    def back(self, source, other):
        if source:
            other.append((formula.write(self.root), self.where()))
            text, place = source.pop()
            self.root = formula.read(text)
            steps = self.steps()
            self.row, self.at = steps[min(place, len(steps) - 1)]
            self.anchor = None
            self.settle()

    def settle(self):
        self.lit = True
        if self.hasFocus():
            self.blink.start()
        self.lay()
        self.changed.emit()

    def set_text(self, text):
        self.remember()
        self.root = formula.read(text)
        self.row, self.at, self.anchor = self.root, len(self.root), None
        self.settle()

    # ----- changing it --------------------------------------------------------------------------------------
    def chosen(self):
        if self.anchor is None or self.anchor == self.at:
            return None
        return min(self.anchor, self.at), max(self.anchor, self.at)

    def cut_out(self):
        """The chosen signs, taken out of the formula."""
        span = self.chosen()
        self.anchor = None
        if not span:
            return Row()
        out = Row(self.row[span[0]:span[1]])
        del self.row[span[0]:span[1]]
        self.at = span[0]
        return out

    def full(self):
        return len(formula.write(self.root)) >= MOST

    def put(self, *nodes):
        for node in nodes:
            self.row.insert(self.at, node)
            self.at += 1

    def go_into(self, node):
        """To the first empty place of a sign just put in; after it where there is none."""
        spare = next((row for row in node.rows() if not row), None)
        if spare is not None:
            self.row, self.at = spare, 0

    def before(self):
        """What belongs together just before the caret, as the top of a fraction: a number, a letter with its powers, (...)."""
        n, row = self.at, self.row
        while n > 0:
            node = row[n - 1]
            if node.kind == "char" and node.value in CLOSE + "|":
                first = formula._pairs(row[:n]).get(n - 1)
                if first is None or first[1]:
                    break
                n = first[0]
            elif node.kind == "char" and (node.value.isalnum() or node.value in ".,°′∞!%") or node.kind not in ("char",):
                n -= 1
            else:
                break
        return n

    def add(self, what):
        """One of the signs with places of their own; what is chosen goes into it."""
        if self.full():
            return
        self.remember()
        held = self.cut_out()
        if what in ("up", "down"):
            if held:
                self.put(*held)
            last = self.row[self.at - 1] if self.at else None
            if last is None or last.kind != "script":
                last = Node("script")
                self.put(last)
            row = last.parts.setdefault(what, Row())
            self.row, self.at = row, len(row)
        elif what == "over":                              # "/": of what stands before the caret
            if not held:
                first = self.before()
                held = Row(self.row[first:self.at])
                del self.row[first:self.at]
                self.at = first
            node = Node("frac", a=held, b=Row())
            self.put(node)
            self.go_into(node)
        else:
            nodes = {"frac": lambda: [Node("frac", a=held, b=Row())], "root": lambda: [Node("root", a=held)],
                     "nroot": lambda: [Node("root", a=held, n=Row())],
                     "hat": lambda: [Node("over", "hat", a=held)],
                     "vec": lambda: [Node("over", "vec", a=held)], "overline": lambda: [Node("over", "overline", a=held)],
                     "sum": lambda: [Node("char", "∑"), Node("script", down=Row(), up=Row())],
                     "int": lambda: [Node("char", "∫"), Node("script", down=Row(), up=Row())],
                     "lim": lambda: [Node("fn", "lim"), Node("script", down=Row())],
                     "log": lambda: [Node("fn", "log"), Node("script", down=Row())],
                     "system": lambda: [Node("table", "{", cells=[[Row()], [Row()]])],
                     "matrix": lambda: [Node("char", "("), Node("table", cells=[[Row(), Row()], [Row(), Row()]]), Node("char", ")")]}
            if what in ("()", "||"):
                self.put(Node("char", what[0]), *held, Node("char", what[1]))
                if not held:
                    self.at -= 1
            else:
                made = nodes[what]()
                self.put(*made)
                target = next((node for node in made if node.rows() and any(not row for row in node.rows())), None)
                if target is not None:
                    self.go_into(target)
        self.settle()

    def type(self, words):
        """Letters and signs as they come from the keyboard."""
        for sign in words:
            if self.full():
                break
            if sign == "/":
                self.add("over")
            elif sign == "^" and self.beside():
                pass
            elif sign in "^_":
                self.add("up" if sign == "^" else "down")
            elif sign in HATS:
                self.add("up")
                self.type(HATS[sign])
            elif sign in SMALL_UP or sign in SMALL_DOWN:
                self.add("up" if sign in SMALL_UP else "down")
                self.type(SMALL_UP.get(sign) or SMALL_DOWN[sign])
                self.leave()
            elif sign == " " and self.row is not self.root:
                self.leave()
            elif formula.known_sign(sign) or sign == " ":
                self.remember()
                self.cut_out()
                self.put(Node("char", TYPED.get(sign, sign)))
                self.join_words()
                self.settle()

    def beside(self):
        """x_1^2: "^" typed in what stands low goes up beside it, not smaller still."""
        around = self.holder(self.row)
        if not around or not self.row or around[0][around[1]].parts.get("down") is not self.row or around[0][around[1]].kind != "script":
            return False
        self.remember()
        self.row = around[0][around[1]].parts.setdefault("up", Row())
        self.at, self.anchor = len(self.row), None
        self.settle()
        return True

    def join_words(self):
        """sin, log, pi and <= become what they stand for."""
        letters = ""
        for node in reversed(self.row[:self.at]):
            if node.kind != "char" or len(letters) > 6:
                break
            letters = node.value + letters
        for name in FUNCTIONS:
            if letters.endswith(name) and name not in ("exp", "mod"):
                first = self.at - len(name)
                self.row[first:self.at] = [Node("fn", name)]
                self.at = first + 1
                return
        if letters[-1:] in "nhs" and self.at > 1:         # arc + sin, sin + h: the longer name
            last = self.row[self.at - 2]
            if last.kind == "fn" and last.value + letters[-1] in FUNCTIONS:
                self.row[self.at - 2:self.at] = [Node("fn", last.value + letters[-1])]
                self.at -= 1
                return
        for words, sign in [*TWO.items(), *WORDS.items()]:
            if letters.endswith(words):
                self.row[self.at - len(words):self.at] = [Node("char", sign)]
                self.at -= len(words) - 1
                return
        if letters.endswith("sqrt"):
            node = Node("root", a=Row())
            self.row[self.at - 4:self.at] = [node]
            self.row, self.at = node.parts["a"], 0

    def leave(self):
        """Out of this place, to the right of the sign it belongs to."""
        around = self.holder(self.row)
        if around:
            self.row, self.at, self.anchor = around[0], around[1] + 1, None
            self.settle()

    def erase(self):
        if self.chosen():
            self.remember()
            self.cut_out()
            return self.settle()
        if self.at:
            node = self.row[self.at - 1]
            inner = node.rows()
            if inner and any(inner):
                self.row, self.at = inner[-1], len(inner[-1])          # into it first: a large thing is not gone at one touch
                return self.settle()
            self.remember()
            del self.row[self.at - 1]
            self.at -= 1
            return self.settle()
        around = self.holder(self.row)
        if around is None:
            return None
        self.remember()
        row, n = around
        node = row[n]
        if node.kind == "script" and len(node.parts) > 1 and not self.row:
            name = next(name for name, part in node.parts.items() if part is self.row)
            del node.parts[name]
            self.row, self.at = row, n + 1
        else:                                             # the sign goes, what stood in it stays
            rows = node.rows()
            before = sum(len(inner) for inner in rows[:next(k for k, inner in enumerate(rows) if inner is self.row)])
            row[n:n + 1] = [one for inner in rows for one in inner]
            self.row, self.at = row, n + before
        return self.settle()

    def erase_after(self):
        if self.chosen():
            return self.erase()
        steps, here = self.steps(), self.where()
        if here + 1 < len(steps):
            self.row, self.at = steps[here + 1]
            self.erase()
        return None

    # ----- the caret ----------------------------------------------------------------------------------------
    def step(self, by, choosing=False):
        if choosing:
            self.anchor = self.at if self.anchor is None else self.anchor
            self.at = max(0, min(len(self.row), self.at + by))
        elif self.chosen():
            self.at = self.chosen()[0 if by < 0 else 1]
            self.anchor = None
        else:
            steps = self.steps()
            self.row, self.at = steps[max(0, min(len(steps) - 1, self.where() + by))]
            self.anchor = None
        self.settle_caret()

    def settle_caret(self):
        self.lit = True
        if self.hasFocus():
            self.blink.start()
        self.lay()

    def climb(self, by):
        """Up and down: to the nearest place above or below."""
        x, y, up, down = self.caret()
        middle, best = y - (up - down) / 2, None
        for row, at in self.steps():
            if row is self.row:
                continue
            ax, ay, high, low = self.caret(row, at)
            away = (ay - (high - low) / 2 - middle) * by
            if away > 2:
                price = away + abs(ax - x) * .8
                if best is None or price < best[0]:
                    best = price, row, at
        if best:
            self.row, self.at, self.anchor = best[1], best[2], None
        self.settle_caret()

    def next_hole(self, by):
        """Tab: to the next empty place; without one, out to the right."""
        steps, here = self.steps(), self.where()
        for k in range(1, len(steps) + 1):
            row, at = steps[(here + by * k) % len(steps)]
            if not row and row is not self.row:
                self.row, self.at, self.anchor = row, at, None
                return self.settle_caret()
        return self.leave()

    def place_at(self, point):
        point = point - self.corner()
        best = None
        for row, x, y, gaps, up, down in self.box.rows:
            box = QRectF(min(gaps) - 3, y - up, max(gaps) - min(gaps) + 6, up + down)
            dx = max(box.left() - point.x(), 0, point.x() - box.right())
            dy = max(box.top() - point.y(), 0, point.y() - box.bottom())
            price = (dx + dy, box.width() * box.height())
            if best is None or price < best[0]:
                best = price, row, min(range(len(row) + 1), key=lambda n: abs(self.caret(row, n)[0] - point.x()))
        return best[1], best[2]

    # ----- events -------------------------------------------------------------------------------------------
    def event(self, event):
        if event.type() == QEvent.Type.ShortcutOverride:
            event.accept()                                # the editor's own keys stay out while a formula is written
            return True
        if event.type() == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            self.next_hole(-1 if event.key() == Qt.Key.Key_Backtab else 1)
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        key, choosing = event.key(), bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        K, S = Qt.Key, QKeySequence.StandardKey
        control = event.modifiers() & Qt.KeyboardModifier.ControlModifier and not event.modifiers() & Qt.KeyboardModifier.AltModifier
        if event.matches(S.Undo):
            self.back(self.past, self.future)
        elif event.matches(S.Redo):
            self.back(self.future, self.past)
        elif event.matches(S.Copy) or event.matches(S.Cut):
            span = self.chosen()
            if span:
                QGuiApplication.clipboard().setText(formula.write(self.row[span[0]:span[1]]))
                if event.matches(S.Cut):
                    self.erase()
        elif event.matches(S.Paste):
            self.paste(QGuiApplication.clipboard().text())
        elif event.matches(S.SelectAll):
            self.row, self.anchor, self.at = self.root, 0, len(self.root)
            self.settle_caret()
        elif control and key in (K.Key_Equal, K.Key_Plus):
            self.add("up" if key == K.Key_Plus else "down")
        elif key in (K.Key_Return, K.Key_Enter):
            self.accepted.emit()
        elif key == K.Key_Escape:
            event.ignore()
        elif key in (K.Key_Left, K.Key_Right):
            self.step(-1 if key == K.Key_Left else 1, choosing)
        elif key in (K.Key_Up, K.Key_Down):
            self.climb(-1 if key == K.Key_Up else 1)
        elif key in (K.Key_Home, K.Key_End):
            self.anchor = (self.at if self.anchor is None else self.anchor) if choosing else None
            self.at = 0 if key == K.Key_Home else len(self.row)
            self.settle_caret()
        elif key == K.Key_Backspace:
            self.erase()
        elif key == K.Key_Delete:
            self.erase_after()
        elif event.text() and not control and event.text().isprintable():
            self.type(event.text())
        else:
            event.ignore()

    def inputMethodEvent(self, event):
        self.type("".join(sign for sign in event.commitString() if sign.isprintable()))
        event.accept()

    def inputMethodQuery(self, query):
        if query == Qt.InputMethodQuery.ImEnabled:
            return True
        if query == Qt.InputMethodQuery.ImCursorRectangle:
            x, y, up, down = self.caret()
            return QRectF(self.corner().x() + x, self.corner().y() + y - up, 1, up + down).toRect()
        return super().inputMethodQuery(query)

    def paste(self, words):
        """A formula written in TeX comes in as a formula, anything else sign by sign."""
        words = " ".join(words.split())[:MOST].strip("$ ")
        if words.startswith(("\\(", "\\[")):
            words = words[2:].removesuffix("\\)").removesuffix("\\]")
        if not words:
            return
        self.remember()
        self.cut_out()
        made = formula.read(words) if any(sign in words for sign in "\\^_{") else row_of(words)
        if len(formula.write(self.root)) + len(formula.write(made)) <= MOST:
            self.put(*made)
        self.settle()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus()
            self.row, self.at = self.place_at(event.position())
            self.anchor = None
            self.settle_caret()

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            row, at = self.place_at(event.position())
            if row is self.row:
                self.anchor = self.at if self.anchor is None else self.anchor
                self.at = at
                self.settle_caret()

    def mouseDoubleClickEvent(self, _event):
        self.anchor, self.at = 0, len(self.row)
        self.settle_caret()

    def focusInEvent(self, event):
        self.settle_caret()
        self.blink.start()
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self.blink.stop()
        self.lit = False
        self.update()
        super().focusOutEvent(event)

    def turn_caret(self):
        self.lit = not self.lit
        self.update()

    def resizeEvent(self, event):
        self.lay()
        super().resizeEvent(event)

    def sizeHint(self):
        return QSize(500, 124)

    def paintEvent(self, _event):
        c, p = tokens(self), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(c["accent"] if self.hasFocus() else c["field"]), 1))
        p.setBrush(QColor(c["field"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), CORNER, CORNER)
        p.setClipRect(self.rect().adjusted(2, 2, -2, -2))
        p.translate(self.corner())
        for hole in self.box.holes:
            here = self.hasFocus() and not self.row and QRectF(hole).adjusted(-3, -3, 3, 3).contains(
                QPointF(self.caret()[0], hole.center().y())) and abs(self.caret()[1] - hole.bottom()) < hole.height()
            p.setPen(QPen(QColor(c["accent"] if here else c["muted"]), 1, Qt.PenStyle.SolidLine if here else Qt.PenStyle.DotLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            if len(self.root) or here is False:
                p.drawRect(hole)
        span = self.chosen()
        if span:
            (left, y, up, down), right = self.caret(self.row, span[0]), self.caret(self.row, span[1])[0]
            shade = QColor(c["accent"])
            shade.setAlphaF(.28)
            p.fillRect(QRectF(left, y - up, right - left, up + down), shade)
        p.fillPath(self.box.path, QColor(c["ink"]))
        if self.lit and self.hasFocus() and not span:
            x, y, up, down = self.caret()
            p.fillRect(QRectF(x - .75, y - up * 1.02, 1.5, up * 1.02 + down), QColor(c["accent"]))


class SignButton(QAbstractButton):
    """A sign or a small formula, drawn as it will stand."""

    def __init__(self, shown, tip, call, wide=54, tall=42, size=19):
        super().__init__()
        self.shown, self.size = shown, size
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)       # the caret stays where it is
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setToolTip(str(tip))
        self.setAccessibleName(str(tip))
        self.setMinimumSize(wide, tall)
        self.clicked.connect(lambda _=False: call())

    def sizeHint(self):
        return self.minimumSize()

    def paintEvent(self, _event):
        c, p = tokens(self), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(c["field_over"] if self.underMouse() or self.isDown() else c["field"]))
        p.drawRoundedRect(box, CORNER, CORNER)
        made = formula.laid(formula.read(self.shown), self.size, True)
        around = made.path.boundingRect()
        for hole in made.holes:
            around = around.united(hole)
        scale = min(1.0, (box.width() - 10) / max(1, around.width()), (box.height() - 8) / max(1, around.height()))
        p.translate(box.center())
        p.scale(scale, scale)
        p.translate(-around.center())
        p.setPen(QPen(QColor(c["muted"]), 1 / scale))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for hole in made.holes:
            p.drawRect(hole)
        p.fillPath(made.path, QColor(c["ink"]))


PARTS = (("frac", r"\frac{}{}", "Fraction"), ("up", "x^{}", "Superscript"), ("down", "x_{}", "Subscript"), ("root", r"\sqrt{}", "Square root"),
         ("nroot", r"\sqrt[n]{}", "Root"), ("()", "({})", "Brackets"), ("||", "|x|", "Absolute value"), ("log", r"\log_{}", "Logarithm"),
         ("sum", r"\sum_{}^{}", "Sum"), ("int", r"\int_{}^{}", "Integral"), ("lim", r"\lim_{}", "Limit"), ("vec", r"\vec{AB}", "Vector"),
         ("overline", r"\overline{AB}", "Line over"), ("hat", r"\hat{A}", "Angle"),
         ("system", r"\begin{cases}{}\\{}\end{cases}", "System of equations"),
         ("matrix", r"\begin{pmatrix}{}&{}\\{}&{}\end{pmatrix}", "Matrix"))
SIGNS = "+−×÷·±=≠≈<>≤≥°π∞%′→⇒⇔⇌∠△⊥∥∈∉⊂∪∩∅∀∃ℕℤℚℝ∆"
GREEK = "αβγδεζηθικλμνξπρστυφχψωΓΔΘΛΞΠΣΦΨΩ"
READY = (r"x=\frac{-b±\sqrt{b^2-4ac}}{2a}", "a^2+b^2=c^2", "(a+b)^2=a^2+2ab+b^2", "a^2-b^2=(a-b)(a+b)", "A=πr^2", r"V=\frac{4}{3}πr^3",
         r"m=\frac{y_2-y_1}{x_2-x_1}", r"\sin^2α+\cos^2α=1", r"\frac{a}{\sin A}=\frac{b}{\sin B}", "E=mc^2", "F=ma", r"v=\frac{Δx}{Δt}",
         r"6\text{CO}_2+6\text{H}_2\text{O}→\text{C}_6\text{H}_{12}\text{O}_6+6\text{O}_2", "pV=nRT", r"\int_a^b f(x)dx=F(b)-F(a)")


class FormulaWindow(ToolWindow):
    """`text`: the formula to change; `made` holds the new one after OK."""

    def __init__(self, parent, text=""):
        super().__init__(parent, "Formula")
        self.setFixedWidth(560)
        self.made = None
        self.field = FormulaEdit(text)
        self.field.accepted.connect(self.take)
        self.body.addWidget(self.field)
        parts = QGridLayout()
        parts.setSpacing(6)
        for n, (what, shown, name) in enumerate(PARTS):
            parts.addWidget(SignButton(shown, msg(name), lambda what=what: self.add(what), 54, 50), n // 8, n % 8)
        self.body.addLayout(parts)
        self.tabs, line = QButtonGroup(self), QHBoxLayout()
        line.setSpacing(6)
        self.pages = QStackedWidget()
        self.pages.setObjectName("toolPlain")
        for n, (name, make) in enumerate((("Signs", self.signs(SIGNS)), ("Greek letters", self.signs(GREEK)), ("Ready-made", self.ready()), ("Handwriting", self.hand()))):
            button = localized_widget(QPushButton, msg(name))
            button.setObjectName("pick")
            button.setCheckable(True)
            button.setAutoDefault(False)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.tabs.addButton(button, n)
            line.addWidget(button, 1)
            self.pages.addWidget(make)
        self.tabs.button(0).setChecked(True)
        self.tabs.idClicked.connect(self.pages.setCurrentIndex)
        self.body.addLayout(line)
        self.body.addWidget(self.pages)
        foot = QHBoxLayout()
        foot.setContentsMargins(0, 6, 0, 0)
        foot.setSpacing(8)
        foot.addStretch()
        cancel, done = localized_widget(QPushButton, msg("Cancel")), localized_widget(QPushButton, msg("OK"))
        done.setObjectName("primary")
        self.done_button = done
        for button, call in ((cancel, self.reject), (done, self.take)):
            button.setAutoDefault(False)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, call=call: call())
            foot.addWidget(button)
        self.body.addLayout(foot)
        self.field.changed.connect(self.refresh)
        self.refresh()
        self.field.setFocus()

    def refresh(self):
        self.done_button.setEnabled(not formula.empty(self.field.text()))
        if self.pad is not None and self.base is not None and not self.reading:
            self.base = None                              # changed by hand: what was read stays, new writing goes on from there
            self.pad.wipe()

    def add(self, what):
        self.field.add(what)
        self.field.setFocus()

    def signs(self, signs):
        page = QWidget()
        page.setObjectName("toolPlain")
        grid = QGridLayout(page)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(4)
        for n, sign in enumerate(signs):
            grid.addWidget(SignButton(formula.write(row_of(sign)), sign, lambda sign=sign: self.write(sign), 36, 34, 17), n // 13, n % 13)
        grid.setRowStretch(9, 1)
        return page

    def write(self, sign):
        self.field.type(sign)
        self.field.setFocus()

    def ready(self):
        page = QWidget()
        page.setObjectName("toolPlain")
        grid = QGridLayout(page)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(4)
        for n, words in enumerate(READY):
            grid.addWidget(SignButton(words, formula.spoken(formula.read(words)), lambda words=words: self.use(words), 160, 34, 14), n // 3, n % 3)
        return page

    def hand(self):
        from app.widgets.formula_pad import pad_page
        page, self.pad = pad_page()
        self.base, self.reading = None, False
        if self.pad is not None:
            self.pad.started.connect(self.hand_starts)
            self.pad.read.connect(self.hand_reads)
            self.finished.connect(lambda _=0: self.pad.close_engine())
        return page

    def hand_starts(self):
        """The writing goes in where the caret is now, and each new reading takes the place of the one before."""
        self.field.remember()
        self.field.cut_out()
        self.base = formula.write(self.field.root), self.field.where()

    def hand_reads(self, words):
        if self.base is None:
            return
        self.reading = True
        field = self.field
        field.root = formula.read(self.base[0])
        steps = field.steps()
        field.row, field.at = steps[min(self.base[1], len(steps) - 1)]
        field.anchor = None
        made = formula.read(words)
        if len(self.base[0]) + len(formula.write(made)) <= MOST:
            field.put(*made)
        field.settle()
        self.reading = False

    def use(self, words):
        self.field.paste(words) if not formula.empty(self.field.text()) else self.field.set_text(words)
        self.field.setFocus()

    def take(self):
        if not formula.empty(self.field.text()):
            self.made = self.field.text()
            self.accept()


def ask(parent, text=""):
    """The formula written in the window, or None."""
    window = FormulaWindow(parent, text)
    window.exec()
    made = window.made
    window.deleteLater()
    return made
