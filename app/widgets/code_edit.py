"""Typing code: colours while writing, Tab and Enter as programs expect them, and the box over code on a slide."""
from bisect import bisect_right

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QSyntaxHighlighter, QTextBlockFormat, QTextCharFormat, QTextCursor, QTextOption, QWheelEvent
from PySide6.QtWidgets import QFrame, QTextEdit

from app.code_colours import clean, parts
from app.code_items import _unit_font, colours, laid

STEP = "    "


class Colours(QSyntaxHighlighter):
    """`find(text)` gives (start, end, kind); `inks` the colour of each kind."""

    def __init__(self, document, find, inks):
        super().__init__(document)
        self.find, self.inks, self.text, self.seen, self.rows, self.busy = find, inks, None, -1, {}, False
        document.contentsChanged.connect(self.sweep)

    def look(self):
        """The coloured parts of every line, read again when the text is another one."""
        document = self.document()
        if self.text is not None and self.seen == document.revision():
            return
        self.seen, text = document.revision(), document.toPlainText()
        if text == self.text:
            return
        self.text, self.rows, starts, at = text, {}, [0], 0
        places = None
        if any(c > "\uffff" for c in text):          # Qt counts such a character as two
            places = [0]
            for c in text:
                places.append(places[-1] + (2 if c > "\uffff" else 1))
        for n, c in enumerate(text):
            if c == "\n":
                starts.append((places[n] if places else n) + 1)
        size = places[-1] if places else len(text)
        starts.append(size + 1)
        for start, end, kind in self.find(text):
            if places:
                start, end = places[start], places[end]
            row = bisect_right(starts, start) - 1
            while row < len(starts) - 1 and starts[row] < end:
                first, last = max(start, starts[row]) - starts[row], min(end, starts[row + 1] - 1) - starts[row]
                if last > first:
                    self.rows.setdefault(row, []).append((first, last, kind))
                row += 1

    @staticmethod
    def stamp(row):
        return hash(tuple(row)) & 0x7FFFFFFF if row else 0

    def highlightBlock(self, _row):
        self.look()
        row = self.rows.get(self.currentBlock().blockNumber(), ())
        for first, last, kind in row:
            form = QTextCharFormat()
            form.setForeground(QColor(self.inks[kind]))
            if kind == "wrong":
                form.setUnderlineStyle(QTextCharFormat.UnderlineStyle.WaveUnderline)
                form.setUnderlineColor(QColor(self.inks[kind]))
            self.setFormat(first, last - first, form)
        self.setCurrentBlockState(self.stamp(row))

    def sweep(self):
        """Lines further on that the change coloured differently (code that lost its first line, say)."""
        if self.busy:
            return
        self.busy = True
        self.look()
        block = self.document().firstBlock()
        while block.isValid():
            if max(0, block.userState()) != self.stamp(self.rows.get(block.blockNumber(), ())):
                self.rehighlightBlock(block)
            block = block.next()
        self.busy = False


def code_key(editor, event):
    """Tab, Shift+Tab, Enter and Backspace in code: True when the key was used here."""
    key, cursor = event.key(), editor.textCursor()
    plain = not event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
    if key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab) and plain:
        back = key == Qt.Key.Key_Backtab or bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        document = editor.document()
        first, last = document.findBlock(cursor.selectionStart()), document.findBlock(max(cursor.selectionStart(), cursor.selectionEnd() - 1))
        cursor.beginEditBlock()
        if back or first != last:
            block = first
            while block.isValid():
                spot = QTextCursor(block)
                if back:
                    spare = len(block.text()) - len(block.text().lstrip(" "))
                    for _ in range(min(len(STEP), spare)):
                        spot.deleteChar()
                elif block.text().strip():
                    spot.insertText(STEP)
                if block == last:
                    break
                block = block.next()
        else:
            cursor.insertText(" " * (len(STEP) - cursor.positionInBlock() % len(STEP)))
        cursor.endEditBlock()
        return True
    if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and plain:
        before = cursor.block().text()[:cursor.positionInBlock()] if not cursor.hasSelection() else ""
        room = before[:len(before) - len(before.lstrip(" "))]
        if before.rstrip().endswith((":", "{", "(", "[")) and editor.indents:
            room += STEP
        cursor.insertText("\n" + room)
        editor.ensureCursorVisible()
        return True
    if key == Qt.Key.Key_Backspace and plain and not cursor.hasSelection():
        before = cursor.block().text()[:cursor.positionInBlock()]
        if before and not before.strip(" ") and len(before) % len(STEP) == 0:
            cursor.movePosition(QTextCursor.MoveOperation.Left, QTextCursor.MoveMode.KeepAnchor, len(STEP))
            cursor.removeSelectedText()
            return True
    return False


class SlideCodeEdit(QTextEdit):
    """Laid over the code's own letters; the box, its numbers and its colour are the slide's drawing."""
    finished = Signal()
    indents = True

    def __init__(self, canvas):
        super().__init__(canvas)
        self.item, self.closing, self.letters = None, False, None
        self.setAcceptRichText(False)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWordWrapMode(QTextOption.WrapMode.NoWrap)
        self.document().setDocumentMargin(0)
        self.colours = Colours(self.document(), lambda text: parts(text, self.item["lang"]) if self.item else (), {})

    def open(self, item):
        self.closing, self.item = True, item
        look = colours(item)
        self.colours.inks, self.colours.text = look, None
        self.setStyleSheet(f"QTextEdit {{background:transparent;border:0;padding:0;color:{look['ink']};}}")
        self.setPlainText(item.get("text", ""))
        self.document().clearUndoRedoStacks()
        self.closing = False

    def place(self, scale):
        """Its letters exactly where the drawing has them."""
        item, made, self.scale = self.item, laid(self.item), scale
        blocked = self.blockSignals(True)
        self.setGeometry(round((item["x"] + made.left) * scale), round((item["y"] + made.pad) * scale),
                         max(8, round((made.w - made.left - made.pad * .3) * scale)), max(8, round((made.h - 2 * made.pad) * scale) + 2))
        self.letters = _unit_font()                  # in points: whole pixels would make the lines longer or shorter than drawn
        self.letters.setPointSizeF(max(1.0, made.size * scale * 72 / self.logicalDpiY()))
        self.document().setDefaultFont(self.letters)
        form = QTextBlockFormat()
        form.setLineHeight(made.row * scale, QTextBlockFormat.LineHeightTypes.FixedHeight.value)
        whole = QTextCursor(self.document())
        whole.select(QTextCursor.SelectionType.Document)
        whole.joinPreviousEditBlock()                # part of the typing: undo takes one step, not two
        whole.mergeBlockFormat(form)
        whole.endEditBlock()
        self.blockSignals(blocked)

    def changeEvent(self, event):
        super().changeEvent(event)                   # the window's style, given when the box is shown, brings its own letters
        if self.item is not None and self.letters is not None and self.document().defaultFont() != self.letters:
            self.document().setDefaultFont(self.letters)

    def moved_up(self):
        """How far code too long for its box is scrolled, in slide units."""
        return self.verticalScrollBar().value() / self.scale

    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            # The box grows, or the slide around it: as when nothing is being written.
            spot = QPointF(self.viewport().mapTo(self.parentWidget(), event.position().toPoint()))
            self.parentWidget().wheelEvent(QWheelEvent(spot, event.globalPosition(), event.pixelDelta(), event.angleDelta(),
                                                       event.buttons(), event.modifiers(), event.phase(), event.inverted()))
            event.accept()
        else:
            super().wheelEvent(event)

    def insertFromMimeData(self, source):
        if source.hasText():
            self.textCursor().insertText(clean(source.text()))

    def dragEnterEvent(self, event):
        event.ignore()                               # a file dropped here goes to the slide

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.finished.emit()
        elif not code_key(self, event):
            super().keyPressEvent(event)

    def event(self, event):
        # Tab must reach keyPressEvent instead of moving the focus to another widget.
        if event.type() == event.Type.KeyPress and event.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            self.keyPressEvent(event)
            return True
        if event.type() == event.Type.ShortcutOverride:
            from app.widgets.common import keeps_key
            event.setAccepted(keeps_key(event))
            return True
        return super().event(event)

    def contextMenuEvent(self, event):
        menu = self.createStandardContextMenu(event.pos())
        menu.exec(event.globalPos())
        menu.deleteLater()
