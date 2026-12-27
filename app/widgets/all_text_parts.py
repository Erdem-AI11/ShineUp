"""The pieces of the All text view: one text to type in, one slide's card, and the view's look."""
import math

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontDatabase, QKeySequence, QPainter, QPixmap, QTextBlockFormat, QTextCursor
from PySide6.QtWidgets import QAbstractButton, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QTextEdit, QVBoxLayout, QWidget

from app.all_text import LIMITS, NOTES, read, slide_fields
from app.core import localized_widget, msg, set_caption
from app.slide_size import slide_size


def python_index(text, index):
    """Qt counts some letters (emoji) as two; the place in Python's count."""
    return len(text.encode("utf-16-le")[:index * 2].decode("utf-16-le", "ignore"))


def text_ranks(items):
    """How each text box is set: the slide's heading, a strong line, a small label or plain text."""
    boxes = {index: item.get("font", 36) for index, item in enumerate(items)
             if item.get("type", "text") == "text" and not item.get("countdown") and not item.get("from_master") and str(item.get("text", "")).strip()}
    sizes = sorted(set(boxes.values()), reverse=True)
    ranks = {}
    for index, size in boxes.items():
        item = items[index]
        plain = any(style.get("bold") is False for _start, _end, style in item.get("runs") or ())
        alone = sum(other == size for other in boxes.values()) <= 2
        if size == sizes[0] and alone and (size >= 40 or len(sizes) > 1 and size >= sizes[1] * 1.25):
            ranks[index] = "title"
        elif size <= 12:
            ranks[index] = "small"
        elif len(item["text"]) <= 60 and (item.get("bold") and not plain or len(sizes) > 2 and size >= sizes[-1] * 1.35):
            ranks[index] = "strong"
    return ranks


def is_bullet(text):
    """A list's dot that stands in a box of its own, as imported files have it."""
    text = text.strip()
    return 0 < len(text) <= 2 and not any(letter.isalnum() for letter in text)


def holds(item, widget):
    """A layout's item is the widget, or a layout with it somewhere inside."""
    inner = item.layout()
    return item.widget() is widget or inner is not None and any(holds(inner.itemAt(n), widget) for n in range(inner.count()))


class TextField(QTextEdit):
    """One text, as tall as its words."""
    edited = Signal()
    split = Signal(int)
    step = Signal(int)
    entered = Signal()

    def contextMenuEvent(self, event):
        from app.spelling import fill_menu
        menu = self.createStandardContextMenu(event.pos())
        fill_menu(self, menu, event.pos())
        menu.exec(event.globalPos())
        menu.deleteLater()

    def __init__(self, field, text, rank="body", parent=None):
        super().__init__(parent)
        self.field = field
        self.leading = {"title": 108, "cell": 118}.get(rank, 132)
        place = field[1]
        self.limit = LIMITS.get(place if isinstance(place, str) else place[0])
        self.one_line = self.limit is not None          # a poll's question and answers
        self.setObjectName("allTextField")
        self.setProperty("rank", rank)
        self.setAcceptRichText(False)
        self.setUndoRedoEnabled(False)                  # the view's own undo covers every slide
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(0)
        self.setPlainText(text)
        self._space_lines()
        from app.spelling import attach
        attach(self)
        self.textChanged.connect(self.edited)
        self.document().documentLayout().documentSizeChanged.connect(lambda _size: self.fit_height())

    def _space_lines(self):
        whole = QTextCursor(self.document())
        whole.select(QTextCursor.SelectionType.Document)
        block = QTextBlockFormat()
        block.setLineHeight(self.leading, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
        whole.mergeBlockFormat(block)

    def words(self):
        return self.toPlainText()

    def put(self, text):
        """Show text that did not come from typing here."""
        if text == self.words():
            return
        blocked = self.blockSignals(True)
        place = self.textCursor().position()
        self.setPlainText(text)
        self._space_lines()
        cursor = self.textCursor()
        cursor.setPosition(min(place, self.document().characterCount() - 1))
        self.setTextCursor(cursor)
        self.blockSignals(blocked)
        self.fit_height()

    def trim(self):
        """Never from within textChanged: Qt is still busy with the document then, and crashes."""
        if self.limit and len(self.words()) > self.limit:
            self.put(self.words()[:self.limit])

    def fit_height(self):
        edges = max(0, self.height() - self.viewport().height())
        height = max(1, math.ceil(self.document().size().height())) + edges
        if height != self.minimumHeight() or height != self.maximumHeight():
            self.setFixedHeight(height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_height()

    def wheelEvent(self, event):
        event.ignore()             # the page scrolls, not the field

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.entered.emit()

    def event(self, event):
        # The app's own shortcuts (Esc, Ctrl+Z, arrows...) must not act while words are typed here.
        if event.type() == QEvent.Type.ShortcutOverride:
            control = event.modifiers() & Qt.KeyboardModifier.ControlModifier
            tabs = control and event.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab, Qt.Key.Key_W)
            if not (tabs or event.matches(QKeySequence.StandardKey.Save) or event.key() in (Qt.Key.Key_F5, Qt.Key.Key_F11)):
                event.accept()
                return True
        return super().event(event)

    def cut_here(self):
        if self.field[1] == "text":
            self.split.emit(python_index(self.words(), self.textCursor().position()))

    def keyPressEvent(self, event):
        key, modifiers = event.key(), event.modifiers()
        control = modifiers & Qt.KeyboardModifier.ControlModifier
        enter = key in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
        if key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            back = key == Qt.Key.Key_Backtab or modifiers & Qt.KeyboardModifier.ShiftModifier
            self.step.emit(-1 if back else 1)
        elif enter and control:
            self.cut_here()
        elif enter and self.one_line:
            self.step.emit(1)
        elif key == Qt.Key.Key_Escape or (control and key in (Qt.Key.Key_Z, Qt.Key.Key_Y, Qt.Key.Key_F)):
            event.ignore()         # the view's
        else:
            super().keyPressEvent(event)
            self.trim()
            event.accept()

    def inputMethodEvent(self, event):
        super().inputMethodEvent(event)
        self.trim()

    def insertFromMimeData(self, source):
        text = source.text()
        self.insertPlainText(" ".join(text.split()) if self.one_line else text)
        self.trim()


class SlidePicture(QAbstractButton):
    """The slide as it looks now, in a thin edge."""

    def __init__(self, view):
        super().__init__()
        self.view, self.pixmap = view, QPixmap()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for setter in ("setToolTip", "setAccessibleName"):
            set_caption(self, setter, msg("Open this slide in the editor"))

    def show_picture(self, pixmap):
        self.pixmap = pixmap
        self.update()

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(self.view.colors["back"]))
        if not self.pixmap.isNull():
            painter.drawPixmap(self.rect(), self.pixmap)
        edge, w, h = QColor(self.view.colors["accent" if self.underMouse() else "edge"]), self.width(), self.height()
        for side in ((0, 0, w, 1), (0, h - 1, w, 1), (0, 0, 1, h), (w - 1, 0, 1, h)):    # filled: no gap between pixels
            painter.fillRect(*side, edge)
        painter.end()


class SlideCard(QFrame):
    """A slide's number and picture on the left, its texts on the right, a hairline under it.

    The texts are made when the card comes near the view (fill); until then the card keeps about the
    height it will have. A presentation can hold a thousand texts, and each is a whole text editor."""
    WIDE, NARROW = 208, 132
    READING = 660              # longer lines are hard to read

    def __init__(self, view, entry):
        super().__init__()
        self.view, self.entry = view, entry
        self.fields, self.warnings = {}, {}
        self.stale = True          # the picture waits to be drawn
        self.filled = False
        self.setObjectName("allTextCard")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 26, 0, 26)
        row.setSpacing(0)
        self.number = QLabel()
        self.number.setObjectName("allTextNumber")
        self.number.setFixedWidth(36)
        row.addWidget(self.number, 0, Qt.AlignmentFlag.AlignTop)
        left = QVBoxLayout()
        left.setSpacing(8)
        self.picture = SlidePicture(view)
        self.picture.clicked.connect(lambda: view.leave(entry))
        left.addWidget(self.picture)
        if entry.page.get("skipped"):
            skipped = localized_widget(QLabel, msg("Skipped"))
            skipped.setObjectName("allTextMuted")
            left.addWidget(skipped)
        left.addStretch()
        row.addLayout(left)
        row.addSpacing(18)
        words = QWidget()
        words.setObjectName("allTextPlain")
        words.setMaximumWidth(self.READING)
        self.right = QVBoxLayout(words)
        self.right.setContentsMargins(0, 0, 0, 0)
        self.right.setSpacing(10)
        row.addWidget(words, 100)
        row.addStretch(1)
        self.set_narrow(view.narrow)
        rows = sum(1 + read(entry.items, "", field).count("\n") + len(read(entry.items, "", field)) // 80
                   for field in slide_fields(entry.items))
        self.setMinimumHeight(min(1500, max(self.picture.height() + 53, 53 + rows * 34)))

    def set_narrow(self, narrow):
        width = self.NARROW if narrow else self.WIDE
        wide, tall = slide_size(self.entry.page)
        height = round(min(width * tall / wide, width * .62 * 16 / 9))
        size = QSize(min(width, round(height * wide / tall)), height)
        self.picture.setFixedSize(size)
        self.stale = True

    def set_number(self, number):
        self.number.setText(str(number))

    def set_current(self, current):
        """The slide being worked on has its number in full ink, as in the slide list."""
        if bool(self.number.property("current")) != current:
            self.number.setProperty("current", current)
            self.number.style().polish(self.number)

    def fill(self):
        self.filled = True
        items, group, bullet, listed, headed = self.entry.items, None, None, None, None
        ranks = text_ranks(items)
        for field in slide_fields(items):
            index, place = field
            item = items[index]
            if item.get("type", "text") not in ("table", "poll"):
                rank = "body" if bullet is not None else ranks.get(index, "body")
                edit = self._field(field, rank)
                if rank == "title":
                    self._own_face(edit, item)
                self.warnings[field] = None
                if bullet is None and is_bullet(item["text"]):
                    if listed is None:
                        listed = QVBoxLayout()
                        listed.setSpacing(2)
                        self.right.addLayout(listed)
                    bullet = QHBoxLayout()
                    bullet.setSpacing(0)
                    edit.setFixedWidth(30)
                    bullet.addWidget(edit, 0, Qt.AlignmentFlag.AlignTop)
                    listed.addLayout(bullet)
                elif bullet is not None:
                    bullet.addWidget(edit, 1)
                    bullet = None
                else:
                    listed = None
                    if rank == "strong":           # with the text it heads
                        headed = QVBoxLayout()
                        headed.setSpacing(1)
                        headed.addWidget(edit)
                        self.right.addLayout(headed)
                        continue
                    (headed if headed is not None and rank == "body" else self.right).addWidget(edit)
                headed = None
                continue
            bullet = listed = headed = None
            if group != index:
                group = index
                grid = QGridLayout()
                grid.setContentsMargins(0, 0, 0, 6)
                grid.setSpacing(0)
                self.right.addLayout(grid)
            if item["type"] == "table":
                self._table_cell(grid, item, field)
            else:
                self._poll_line(grid, field)
        if not self.fields:
            empty = localized_widget(QLabel, msg("There is no text to edit on this slide."))
            empty.setObjectName("allTextEmpty")
            empty.setWordWrap(True)
            self.right.addWidget(empty)
        self.notes_caption = localized_widget(QLabel, msg("Speaker notes"))
        self.notes_caption.setObjectName("allTextCaption")
        self.right.addWidget(self.notes_caption)
        notes = self._field(NOTES, "notes")
        set_caption(notes, "setPlaceholderText", msg("Add speaker notes"))
        self.right.addWidget(notes)
        self.right.addStretch()
        self.setMinimumHeight(0)
        self.show_notes(self.view.notes_shown)
        for widget in self.right.parentWidget().findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly):
            if not widget.testAttribute(Qt.WidgetAttribute.WA_WState_ExplicitShowHide):
                widget.show()          # a layout would do it later, and leave them out of the height until then
        self.check_fit()

    @staticmethod
    def _own_face(edit, item):
        """The heading in the slide's own typeface, when this computer has it."""
        family = str(item.get("font_family", "")).replace('"', "")
        if family and not family.startswith("Segoe UI") and QFontDatabase.hasFamily(family):
            edit.setStyleSheet(f'font-family:"{family}";font-weight:{600 if item.get("bold") else 400};')

    def _table_cell(self, grid, item, field):
        """Rows apart by a hairline, the first one as the heading."""
        row, column = field[1][1:]
        edit = self._field(field, "cell")
        edit.setProperty("heading", row == 0)
        grid.addWidget(edit, row * 2, column, Qt.AlignmentFlag.AlignTop)
        grid.setColumnStretch(column, 1)
        if grid.itemAtPosition(row * 2 + 1, 0) is None:
            line = QFrame()
            line.setObjectName("allTextLine")
            line.setFixedHeight(1)
            grid.addWidget(line, row * 2 + 1, 0, 1, len(item["cells"][0]))

    def _poll_line(self, grid, field):
        """The question, and its answers with the letters they have on the slide."""
        if field[1] == "question":
            grid.addWidget(self._field(field, "strong"), 0, 0, 1, 2)
            return
        number = field[1][1]
        letter = QLabel(chr(65 + number))
        letter.setObjectName("allTextLetter")
        letter.setFixedWidth(34)
        grid.addWidget(letter, number + 1, 0, Qt.AlignmentFlag.AlignTop)
        grid.addWidget(self._field(field, "answer"), number + 1, 1)

    def _field(self, field, rank):
        edit = TextField(field, read(self.entry.items, self.entry.notes, field), rank)
        set_caption(edit, "setAccessibleName", msg("Speaker notes") if field == NOTES else msg("Text"))
        edit.edited.connect(lambda: self.view.typed(self, edit))
        edit.split.connect(lambda place: self.view.split(self.entry, field, place))
        edit.step.connect(lambda way: self.view.step_from(self, field, way))
        edit.entered.connect(lambda: self.view.entered(self.entry))
        for moved in (edit.entered, edit.cursorPositionChanged):
            moved.connect(lambda: self.view.cursor_moved(edit))
        self.fields[field] = edit
        return edit

    def _warning(self, field):
        strip = self.warnings[field] = QWidget(self)
        strip.setObjectName("allTextPlain")
        row = QHBoxLayout(strip)
        row.setContentsMargins(16, 0, 0, 0)
        row.setSpacing(8)
        words = localized_widget(QLabel, msg("This text runs off the slide."))
        words.setObjectName("allTextWarn")
        row.addWidget(words)
        button = localized_widget(QPushButton, msg("Make it fit"))
        button.setObjectName("allTextLink")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(lambda: self.view.make_fit(self.entry, field))
        row.addWidget(button)
        row.addStretch()
        edit = self.fields[field]
        place = next(n for n in range(self.right.count()) if holds(self.right.itemAt(n), edit))
        self.right.insertWidget(place + 1, strip)
        return strip

    def show_notes(self, shown):
        if not self.filled:
            return
        self.notes_caption.setVisible(shown)
        self.fields[NOTES].setVisible(shown)

    def reload(self):
        """Texts changed elsewhere (undo, replace): show them."""
        for field, edit in self.fields.items():
            edit.put(read(self.entry.items, self.entry.notes, field))
        self.stale = True
        self.check_fit()

    def check_fit(self):
        for field, strip in list(self.warnings.items()):
            off = self.entry.touched and self.view.runs_off(self.entry, field)
            if off or strip is not None:
                (strip or self._warning(field)).setVisible(off)


# Windows 11's faces drawn for their size; Windows 10 falls back to the older ones.
DISPLAY = '"Segoe UI Variable Display Semibold","Segoe UI Semibold"'
STRONG = '"Segoe UI Variable Text Semibold","Segoe UI Semibold"'
PLAIN = '"Segoe UI Variable Text","Segoe UI"'
SMALL = '"Segoe UI Variable Small","Segoe UI"'


def view_colors(light):
    if light:
        return {"back": "#ffffff", "side": "#f7f8f9", "field": "#ffffff", "ink": "#1d1f23", "text": "#33363c",
                "muted": "#6b6f76", "edge": "#d5d8dd", "line": "#e6e8eb", "hover": "#eceef1", "accent": "#ea3d14",
                "faint": "#b3b8bf", "warn": "#a3540a", "main": "#ea3d14", "button": "#e9ebee",
                "found": "#fde9a9", "found_ink": "#26200c", "now": "#f7b733", "now_ink": "#26200c"}
    return {"back": "#141518", "side": "#1b1d20", "field": "#141518", "ink": "#f2f2f3", "text": "#cfd1d5",
            "muted": "#8f939a", "edge": "#36393f", "line": "#26282c", "hover": "#282b2f", "accent": "#ff7a52",
            "faint": "#5d626a", "warn": "#f0b35c", "main": "#ea3d14", "button": "#2b2d31",
            "found": "#5f4f1e", "found_ink": "#fff3cf", "now": "#f2b632", "now_ink": "#1f1a08"}


def view_style(c):
    return f"""
        QWidget#allTextView {{background:{c['back']};}}
        QWidget#allTextPlain,QScrollArea#allTextScroll,QScrollArea#allTextScroll > QWidget {{background:transparent;border:0;}}
        QFrame#allTextHead {{background:{c['back']};border:0;border-bottom:1px solid {c['line']};}}
        QFrame#allTextSide {{background:{c['side']};border:0;border-left:1px solid {c['line']};}}
        QFrame#allTextSide[narrow="true"] {{border-left:0;border-bottom:1px solid {c['line']};}}
        QFrame#allTextLine {{background:{c['edge']};border:0;}}
        QLabel {{background:transparent;border:0;color:{c['ink']};font-family:{PLAIN};}}
        QLabel#allTextTitle {{font-family:{DISPLAY};font-size:20px;font-weight:400;}}
        QLabel#allTextHeading {{font-family:{STRONG};font-size:13px;font-weight:400;}}
        QLabel#allTextOption {{font-size:13px;}}
        QLabel#allTextMuted {{color:{c['muted']};font-family:{SMALL};font-size:12px;}}
        QLabel#allTextEmpty {{color:{c['muted']};font-size:14px;padding-left:13px;}}
        QLabel#allTextNumber {{color:{c['muted']};font-size:13px;}}
        QLabel#allTextNumber[current="true"] {{color:{c['ink']};font-family:{STRONG};}}
        QLabel#allTextLetter {{color:{c['muted']};font-family:{STRONG};font-size:13px;padding:5px 0 0 13px;}}
        QLabel#allTextCaption {{color:{c['muted']};font-family:{SMALL};font-size:12px;padding:10px 0 0 13px;}}
        QLabel#allTextWarn {{color:{c['warn']};font-size:12px;}}
        QFrame#allTextCard {{background:transparent;border:0;border-bottom:1px solid {c['line']};}}
        QTextEdit#allTextField {{background:transparent;color:{c['text']};border:0;border-left:2px solid transparent;
            border-radius:0;padding:1px 0 1px 14px;font-family:{PLAIN};font-size:15px;
            selection-background-color:{c['accent']};selection-color:#ffffff;}}
        QTextEdit#allTextField:hover {{border-left-color:{c['edge']};}}
        QTextEdit#allTextField:focus {{border-left-color:{c['accent']};color:{c['ink']};}}
        QTextEdit#allTextField[rank="title"] {{color:{c['ink']};font-family:{DISPLAY};font-size:24px;font-weight:400;}}
        QTextEdit#allTextField[rank="strong"] {{color:{c['ink']};font-family:{STRONG};font-weight:400;}}
        QTextEdit#allTextField[rank="small"] {{color:{c['muted']};font-family:{SMALL};font-size:13px;}}
        QTextEdit#allTextField[rank="answer"] {{padding:4px 0 4px 8px;}}
        QTextEdit#allTextField[rank="cell"] {{font-size:14px;padding:7px 8px 7px 14px;}}
        QTextEdit#allTextField[rank="cell"][heading="true"] {{color:{c['ink']};font-family:{STRONG};font-weight:400;}}
        QTextEdit#allTextField[rank="notes"] {{font-size:14px;color:{c['muted']};}}
        QTextEdit#allTextField[rank="notes"]:focus,QTextEdit#allTextField[rank="small"]:focus {{color:{c['ink']};}}
        QLineEdit#allTextSearch {{background:{c['field']};color:{c['ink']};border:1px solid {c['edge']};border-radius:3px;
            padding:0 9px;font-family:{PLAIN};font-size:13px;selection-background-color:{c['accent']};selection-color:#ffffff;}}
        QLineEdit#allTextSearch:focus {{border-color:{c['accent']};}}
        QPushButton#allTextButton,QPushButton#allTextDone {{background:{c['button']};color:{c['ink']};border:0;border-radius:3px;
            padding:0 12px;min-height:32px;max-height:32px;font-family:{PLAIN};font-size:13px;font-weight:400;}}
        QComboBox#allTextFont {{background:{c['field']};color:{c['ink']};border:1px solid {c['edge']};border-radius:3px;
            padding:0 9px;min-height:32px;max-height:32px;font-family:{PLAIN};font-size:13px;font-weight:400;}}
        QComboBox#allTextFont::drop-down {{border:0;width:22px;}}
        QComboBox#allTextFont::down-arrow {{image:none;}}
        QComboBox#allTextFont QAbstractItemView {{background:{c['back']};color:{c['ink']};border:1px solid {c['edge']};outline:0;
            selection-background-color:{c['button']};selection-color:{c['ink']};}}
        QPushButton#allTextIcon {{background:transparent;color:{c['ink']};border:0;border-radius:3px;padding:0;
            min-width:30px;max-width:30px;min-height:30px;max-height:30px;font-family:{STRONG};font-size:13px;font-weight:400;}}
        QPushButton#allTextButton:hover {{background:{c['edge']};}}
        QPushButton#allTextDone,QPushButton#allTextDone:hover {{background:{c['main']};color:#ffffff;font-family:{STRONG};padding:0 20px;}}
        QPushButton#allTextIcon:hover {{background:{c['hover']};}}
        QPushButton#allTextButton:disabled,QPushButton#allTextIcon:disabled {{color:{c['faint']};}}
        QPushButton#allTextIcon:checked {{background:{c['button']};color:{c['accent']};}}
        QPushButton#allTextLink {{background:transparent;color:{c['ink']};border:0;border-radius:3px;padding:1px 6px;
            font-family:{PLAIN};font-size:12px;font-weight:400;text-decoration:underline;min-height:20px;}}
        QPushButton#allTextLink:hover {{background:{c['hover']};}}
        QScrollBar:vertical {{background:transparent;width:10px;margin:2px;}}
        QScrollBar::handle:vertical {{background:{c['edge']};border-radius:3px;min-height:40px;}}
        QScrollBar::handle:vertical:hover {{background:{c['muted']};}}
        QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{height:0;}}
        QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {{background:transparent;}}
    """
