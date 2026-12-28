"""One line of writing that can hold formulas: a question, an answer. It looks and behaves like the other fields; a formula
stands in it as it will be shown, and a click on it opens it again. `text()` is the string that is kept (app/formula.py)."""
from PySide6.QtCore import QEvent, QMargins, QPointF, QRectF, QSize, QSizeF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QKeySequence, QPyTextObject, QTextCharFormat, QTextCursor, QTextFormat, QTextOption
from PySide6.QtWidgets import QAbstractButton, QTextEdit

from app import formula
from app.core import msg, set_caption
from app.design import CORNER, tokens

KIND, KEPT = QTextFormat.ObjectTypes.UserObject + 7, QTextFormat.Property.UserProperty + 7
SIGN = "\ufffc"
SCALE = 1.12                                      # the letters of a formula beside those of the words


class _Drawn(QPyTextObject):
    """The formula in the line of writing."""

    def shape(self, form, font):
        made = formula.drawn(str(form.property(KEPT)))
        return made, max(1, font.pixelSize()) * SCALE / 100

    def intrinsicSize(self, document, _place, form):
        made, scale = self.shape(form, document.defaultFont())
        # Qt sets the middle of it on the line of writing: as much room under the line as over it keeps it there.
        return QSizeF(made.wide * scale + 4, 2 * max(made.up, made.down) * scale + 2)

    def drawObject(self, painter, rect, document, _place, form):
        made, scale = self.shape(form, document.defaultFont())
        painter.save()
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        painter.translate(rect.left() + 2, rect.center().y())
        painter.scale(scale, scale)
        painter.fillPath(made.path, QColor(tokens(self.parent())["ink"]))
        painter.restore()


class SentenceField(QTextEdit):
    changed = Signal()
    grown = Signal()                              # its height is another one
    scriptChanged = Signal(str)
    entered = Signal()
    LOW, HIGH = 34, 132

    def __init__(self, text="", longest=300, parent=None):
        super().__init__(parent)
        self.longest, self.script, self.formulas = longest, "", True
        self.setAcceptRichText(False)
        self.setTabChangesFocus(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.setObjectName("sentence")
        self.setStyleSheet("QTextEdit#sentence {padding:0;}")          # the room above and below is set in fit()
        font = self.font()
        font.setPixelSize(13)
        self.setFont(font)
        self.document().setDefaultFont(font)
        self.document().setDocumentMargin(0)
        self.drawer = _Drawn(self)
        self.document().documentLayout().registerHandler(KIND, self.drawer)
        self.viewport().setCursor(Qt.CursorShape.IBeamCursor)
        self.kept = ""
        self.setText(text)
        self.document().contentsChanged.connect(self.look_over)
        self.document().documentLayout().documentSizeChanged.connect(lambda _size: self.fit())
        self.fit()

    # ----- like QLineEdit ------------------------------------------------------------------------------------
    def text(self):
        return self.written(0, self.document().characterCount() - 1)

    def written(self, first, last):
        out, block = [], self.document().begin()
        while block.isValid():
            walk = block.begin()
            while not walk.atEnd():
                part = walk.fragment()
                start, words, form = part.position(), part.text(), part.charFormat()
                if form.objectType() == KIND:
                    out += ["\\(" + str(form.property(KEPT)) + "\\)" for n in range(len(words)) if first <= start + n < last]
                else:
                    raw = words.encode("utf-16-le")
                    a, b = max(0, first - start), max(0, min(len(raw) // 2, last - start))
                    out.append(raw[2 * a:2 * b].decode("utf-16-le", "ignore"))
                walk += 1
            block = block.next()
            if block.isValid() and first < block.position() <= last:
                out.append(" ")
        return "".join(out).replace(SIGN, "").replace("\u2028", " ").replace("\u00a0", " ")

    def setText(self, text):
        self.selectAll()
        self.put(text)
        self.document().clearUndoRedoStacks()
        self.kept = self.text()

    def setMaxLength(self, longest):
        self.longest = longest

    def put(self, text):
        """Writes a string, its formulas as formulas, over what is chosen."""
        cursor = self.textCursor()
        cursor.beginEditBlock()
        cursor.removeSelectedText()
        for inside, words in formula.pieces(" ".join(str(text).split("\n"))):
            if inside:
                form = QTextCharFormat()
                form.setObjectType(KIND)
                form.setProperty(KEPT, formula.tidy(words))
                form.setVerticalAlignment(QTextCharFormat.VerticalAlignment.AlignMiddle)
                cursor.insertText(SIGN, form)
            else:
                cursor.insertText(words, QTextCharFormat())
        cursor.endEditBlock()
        self.setTextCursor(cursor)
        self.setCurrentCharFormat(QTextCharFormat())

    def room(self):
        """How many letters still go in over what is chosen."""
        cursor = self.textCursor()
        return self.longest - len(self.kept) + len(self.written(cursor.selectionStart(), cursor.selectionEnd()))

    def look_over(self):
        now = self.text()
        if now == self.kept:
            return
        if len(now) > self.longest and len(now) > len(self.kept):
            place, kept = self.textCursor().position(), self.kept         # some other way in: as it was before
            self.setText(kept)
            cursor = self.textCursor()
            cursor.setPosition(min(place, self.document().characterCount() - 1))
            self.setTextCursor(cursor)
            return
        self.kept = now
        self.changed.emit()

    def fit(self):
        spare_foot = self.empty_foot()
        inside = self.document().documentLayout().documentSize().height() - spare_foot
        high = round(max(self.LOW, min(self.HIGH, inside + 16)))
        spare = max(0, (high - 2 - round(inside)) // 2)
        margins = QMargins(9, spare, 9, -round(spare_foot))
        if self.viewportMargins() != margins:
            self.setViewportMargins(margins)
        if self.height() != high or self.minimumHeight() != high:
            self.setFixedHeight(high)
            self.grown.emit()
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded if inside + 16 > self.HIGH else Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def empty_foot(self):
        """The part of the last line that is only there to hold its formulas on the line of writing."""
        lines = self.document().lastBlock().layout()
        if not lines or not lines.lineCount():
            return 0
        line, scale = lines.lineAt(lines.lineCount() - 1), self.document().defaultFont().pixelSize() * SCALE / 100
        low = QFontMetricsF(self.document().defaultFont()).descent()
        start = self.document().lastBlock().position() + line.textStart()
        for place in range(start, start + line.textLength()):
            kept = self.formula_at(place)
            if kept is not None:
                low = max(low, formula.drawn(kept).down * scale + 2)
        return max(0.0, line.descent() - low)

    def sizeHint(self):
        return QSize(200, self.LOW)

    minimumSizeHint = sizeHint

    # ----- up and down ---------------------------------------------------------------------------------------
    def set_script(self, name):
        """"up" or "down": what is chosen, or what is typed next, stands high or low. The same again ends it."""
        cursor = self.textCursor()
        if cursor.hasSelection():
            words = self.written(cursor.selectionStart(), cursor.selectionEnd())
            start = cursor.selectionStart()
            if len(raised(words, name)) > self.room():
                return
            self.put(raised(words, name))
            cursor = self.textCursor()
            end = cursor.position()
            cursor.setPosition(start)
            cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            self.setTextCursor(cursor)
            return
        self.script = "" if self.script == name else name
        self.scriptChanged.emit(self.script)

    def end_script(self):
        if self.script:
            self.script = ""
            self.scriptChanged.emit("")

    # ----- a formula -----------------------------------------------------------------------------------------
    def open_formula(self, place=None):
        """The window for a new formula at the caret, or for the one at a place in the text."""
        from app.widgets.formula_edit import ask
        if not self.formulas:
            return
        self.end_script()
        cursor, before = self.textCursor(), ""
        if place is not None:
            cursor.setPosition(place)
            cursor.setPosition(place + 1, QTextCursor.MoveMode.KeepAnchor)
            before = self.formula_at(place)
        elif cursor.hasSelection():
            words = self.written(cursor.selectionStart(), cursor.selectionEnd())
            before = "".join(part if inside else formula.write(formula.row_of(part)) for inside, part in formula.pieces(words))
        made = ask(self.window(), before)
        self.setFocus()
        if made is None:
            return
        self.setTextCursor(cursor)
        words = formula.wrap(made)
        if len(words) > self.room():
            from PySide6.QtWidgets import QToolTip
            QToolTip.showText(self.mapToGlobal(self.rect().bottomLeft()), str(msg("The formula is too long for this place.")), self)
            return
        self.put(words)

    def formula_at(self, place):
        cursor = QTextCursor(self.document())
        cursor.setPosition(place)
        cursor.setPosition(min(place + 1, self.document().characterCount() - 1), QTextCursor.MoveMode.KeepAnchor)
        form = cursor.charFormat()
        return str(form.property(KEPT)) if form.objectType() == KIND and cursor.selectedText() == SIGN else None

    def under(self, point):
        """The place of the formula under a point of the field, or None."""
        layout = self.document().documentLayout()
        place = layout.hitTest(point + QPointF(self.horizontalScrollBar().value(), self.verticalScrollBar().value()), Qt.HitTestAccuracy.ExactHit)
        for at in (place, place - 1):
            if at >= 0 and self.formula_at(at) is not None:
                cursor = QTextCursor(self.document())
                cursor.setPosition(at)
                left = self.cursorRect(cursor).left()
                cursor.setPosition(at + 1)
                right = self.cursorRect(cursor).left()
                if left <= point.x() <= right:
                    return at
        return None

    # ----- events --------------------------------------------------------------------------------------------
    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        if not event.buttons():
            over = self.under(event.position()) is not None
            self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.IBeamCursor)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if event.button() == Qt.MouseButton.LeftButton and not self.textCursor().hasSelection():
            place = self.under(event.position())
            if place is not None:
                self.open_formula(place)

    def mousePressEvent(self, event):
        self.end_script()
        super().mousePressEvent(event)

    def event(self, event):
        if event.type() == QEvent.Type.ShortcutOverride and event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier) \
                and event.key() in (Qt.Key.Key_Equal, Qt.Key.Key_Plus):
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        key, held = event.key(), event.modifiers()
        control, alt = bool(held & Qt.KeyboardModifier.ControlModifier), bool(held & Qt.KeyboardModifier.AltModifier)
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.entered.emit()
            return
        if key in (Qt.Key.Key_Equal, Qt.Key.Key_Plus) and control != alt:
            if alt:
                self.open_formula()
            else:
                self.set_script("up" if key == Qt.Key.Key_Plus else "down")
            return
        words = event.text()
        if self.script and words and words.isprintable() and not control:
            letters = formula.UP if self.script == "up" else formula.DOWN
            if words in letters and self.room() > 0:
                self.insertPlainText(letters[words])
                return
            self.end_script()
        elif self.script and key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Escape, Qt.Key.Key_Tab):
            escape = key == Qt.Key.Key_Escape
            self.end_script()
            if escape:
                return
        if key == Qt.Key.Key_Escape:
            event.ignore()                          # closes the window, as in every other field
            return
        if words and words.isprintable() and not control and len(words) > self.room():
            return
        super().keyPressEvent(event)

    def inputMethodEvent(self, event):
        if len(event.commitString()) <= self.room():
            super().inputMethodEvent(event)

    def canInsertFromMimeData(self, source):
        return source.hasText()

    def insertFromMimeData(self, source):
        if source.hasText():
            words = " ".join(source.text().split())
            room = self.room()
            if len(words) > room:
                words = words[:room] if not formula.has_formula(words) else ""
            self.put(words)

    def createMimeDataFromSelection(self):
        from PySide6.QtCore import QMimeData
        cursor, data = self.textCursor(), QMimeData()
        data.setText(self.written(cursor.selectionStart(), cursor.selectionEnd()))
        return data

    def focusOutEvent(self, event):
        if event.reason() != Qt.FocusReason.PopupFocusReason:
            self.end_script()
        super().focusOutEvent(event)


def raised(words, name):
    """Words high or low: in the small letters there are, otherwise as a formula. Those that stand so already come back."""
    letters = formula.UP if name == "up" else formula.DOWN
    back = {small: sign for sign, small in letters.items() if sign != "-"}
    if words and all(sign in back or sign.isspace() for sign in words):
        return "".join(back.get(sign, sign) for sign in words)
    if all(sign in letters or sign.isspace() for sign in words):
        return "".join(letters.get(sign, sign) for sign in words)
    if formula.has_formula(words):
        return words
    row = formula.Row([formula.Node("script", **{name: formula.Row(formula.Node("text", sign) for sign in words.strip())})])
    return "\\(" + formula.write(row) + "\\)"


class ScriptButton(QAbstractButton):
    """x², x₂ and the formula, over the field that is being written in."""

    def __init__(self, kind, tip, keys):
        super().__init__()
        self.kind = kind
        self.setCheckable(kind != "formula")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setFixedSize(36, 30)
        set_caption(self, "setAccessibleName", msg(tip))
        self.tip, self.keys = tip, QKeySequence(keys).toString(QKeySequence.SequenceFormat.NativeText)
        self.setToolTip(f"{msg(tip)} ({self.keys})")

    def paintEvent(self, _event):
        from PySide6.QtGui import QPainter
        c, p = tokens(self), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect())
        p.setPen(Qt.PenStyle.NoPen)
        if self.isChecked():
            p.setBrush(QColor(c["ink"]))
            p.drawRoundedRect(box, CORNER, CORNER)
        elif self.isEnabled() and (self.underMouse() or self.isDown()):
            p.setBrush(QColor(c["field_over"]))
            p.drawRoundedRect(box, CORNER, CORNER)
        ink = QColor(c["panel"] if self.isChecked() else c["ink"])
        if not self.isEnabled():
            ink.setAlphaF(.35)
        paint_sign(p, self.kind, box.center(), 18, ink)


def paint_sign(p, kind, middle, size, ink):
    """x², x₂ or √x about a point."""
    made = formula.drawn({"up": "x^2", "down": "x_2", "formula": r"\sqrt{x}"}[kind])
    around, scale = made.path.boundingRect(), size / 100
    p.save()
    p.translate(middle)
    p.scale(scale, scale)
    p.translate(-around.center())
    p.fillPath(made.path, QColor(ink))
    p.restore()
