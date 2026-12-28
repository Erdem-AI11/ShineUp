"""Bulleted and numbered lists in a text box, as PowerPoint has them.

The text itself stays plain: item["lists"] holds, for each paragraph (each line of item["text"]), None or
{"kind": "bullet" | "number", "lvl": 0-8, "char": "•" (bullets, optional), "scheme": "arabicPeriod"
(numbers), "start": 1, "color": "#rrggbb" (optional), "size": 100 (percent of the text, optional)}.

The marks are drawn beside the text, never typed into it, so the text is what was written and a list
round-trips through PowerPoint as a real list. Old files that typed "• " into the text keep it as text."""
import bisect

from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QFont, QTextLayout, QTextOption

LEVELS = 9
LEVEL_BULLETS = ("•", "–", "▪", "•", "–", "▪", "•", "–", "▪")
BULLETS = ("•", "◦", "▪", "–", "✓", "➤", "★")
SCHEMES = ("arabicPeriod", "arabicParenR", "alphaLcPeriod", "alphaUcPeriod", "romanLcPeriod", "romanUcPeriod")
SCHEME_SAMPLES = {"arabicPeriod": "1. 2. 3.", "arabicParenR": "1) 2) 3)", "alphaLcPeriod": "a. b. c.",
                  "alphaUcPeriod": "A. B. C.", "romanLcPeriod": "i. ii. iii.", "romanUcPeriod": "I. II. III."}
# PowerPoint's Wingdings bullets and the characters they stand for.
WINGDINGS = {"§": "▪", "Ø": "➤", "ü": "✓", "q": "◦", "v": "❖", "l": "•", "n": "▪", "": "•"}


# ----- the stored lists ------------------------------------------------------------------------------------
def entry(value):
    """A clean list entry, or None."""
    if not isinstance(value, dict) or value.get("kind") not in ("bullet", "number"):
        return None
    out = {"kind": value["kind"], "lvl": max(0, min(LEVELS - 1, int(value.get("lvl", 0) or 0)))}
    if out["kind"] == "bullet":
        char = str(value.get("char") or "")
        if char:
            out["char"] = char[:2]
    else:
        out["scheme"] = value.get("scheme") if value.get("scheme") in SCHEMES else "arabicPeriod"
        try:
            start = int(value.get("start", 1) or 1)
        except (TypeError, ValueError):
            start = 1
        if start != 1:
            out["start"] = max(1, min(9999, start))
    if value.get("cont"):
        out["cont"] = True          # a line of the paragraph above (a line break): its indent, no mark
    if value.get("color"):
        color = QColor(str(value["color"]))
        if color.isValid():
            out["color"] = color.name()
    try:
        size = int(value.get("size", 100) or 100)
    except (TypeError, ValueError):
        size = 100
    if size != 100:
        out["size"] = max(25, min(400, size))
    try:
        left, hang = (max(0.0, min(40.0, float(part))) for part in value.get("indent") or ())        # its own, as shares of the letters' size
        out["indent"] = [round(left, 3), round(hang, 3)]
    except (TypeError, ValueError):
        pass
    return out


def paragraphs(item):
    """One entry (or None) for each paragraph of the item's text."""
    count = str(item.get("text", "")).count("\n") + 1
    stored = item.get("lists") or []
    out = [entry(value) for value in stored[:count]]
    return out + [None] * (count - len(out))


def store(item, entries):
    entries = [entry(value) for value in entries]
    if any(entries):
        item["lists"] = entries
    else:
        item.pop("lists", None)


def has_lists(item):
    return any(entry(value) for value in (item.get("lists") or []))


def remap(old_text, new_text, entries):
    """Keeps each paragraph's list entry when the text is edited elsewhere (typing in the All text view,
    the find bar): paragraphs are matched by their content, a new one takes the entry before it."""
    import difflib
    old_lines, new_lines = old_text.split("\n"), new_text.split("\n")
    entries = list(entries) + [None] * (len(old_lines) - len(entries))
    out = [None] * len(new_lines)
    matcher = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    for tag, a0, a1, b0, b1 in matcher.get_opcodes():
        for offset in range(b1 - b0):
            if tag == "equal" or (tag == "replace" and a0 + offset < a1):
                out[b0 + offset] = entries[a0 + offset]
            else:
                out[b0 + offset] = out[b0 + offset - 1] if b0 + offset > 0 else None
    return out


# ----- the marks ---------------------------------------------------------------------------------------------
def roman(value):
    out = ""
    for number, letters in ((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"),
                            (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
        while value >= number:
            out += letters
            value -= number
    return out


def letters(value):
    out = ""
    while value > 0:
        value, rest = divmod(value - 1, 26)
        out = chr(97 + rest) + out
    return out


def number_label(scheme, value):
    if scheme.startswith("alpha"):
        mark = letters(value)
    elif scheme.startswith("roman"):
        mark = roman(value)
    else:
        mark = str(value)
    if "Uc" in scheme:
        mark = mark.upper()
    return mark + (")" if scheme.endswith("ParenR") else ".")


def bullet_char(value):
    return value.get("char") or LEVEL_BULLETS[value["lvl"] % len(LEVEL_BULLETS)]


def labels(entries):
    """The mark before each paragraph ("" where there is none). Numbers count on at their level;
    a paragraph at a shallower level starts the deeper ones again, and a paragraph that is not in
    the list starts them all again."""
    counters, out = {}, []
    for value in entries:
        if value is None:
            counters.clear()
            out.append("")
            continue
        if value.get("cont"):
            out.append("")
            continue
        level = value["lvl"]
        for deeper in [key for key in counters if key > level]:
            del counters[deeper]
        if value["kind"] == "bullet":
            counters.pop(level, None)
            out.append(bullet_char(value))
            continue
        scheme, start = value.get("scheme", "arabicPeriod"), value.get("start", 1)
        previous = counters.get(level)
        number = previous[1] + 1 if previous and previous[0] == scheme else start
        counters[level] = (scheme, number)
        out.append(number_label(scheme, number))
    return out


def indents(item, value):
    """(left margin of the text, hanging width of the mark) in slide px, for a paragraph."""
    font = float(item.get("font", 36) or 36)
    if value.get("indent"):
        return value["indent"][0] * font, value["indent"][1] * font
    hang = max(12.0, font * (1.25 if value["kind"] == "number" else 0.85))
    return hang + value["lvl"] * font * 1.0, hang


def mark_font(item, base_font, value):
    font = QFont(base_font)
    font.setUnderline(False)
    font.setStrikeOut(False)
    size = value.get("size", 100)
    if size != 100:
        font.setPixelSize(max(1, round(font.pixelSize() * size / 100)))
    return font


def mark_color(item, value, paragraph_start=None):
    if value.get("color"):
        return QColor(value["color"])
    from app.rich_text import clean_runs
    if paragraph_start is not None:
        for start, end, style in clean_runs(item.get("runs"), len(str(item.get("text", "")))):
            if start <= paragraph_start < end and style.get("color"):
                return QColor(style["color"])
    return None


# ----- laid out with the text --------------------------------------------------------------------------------
class ListLayout(QTextLayout):
    """A text layout that also draws its list marks."""

    def __init__(self, *args):
        super().__init__(*args)
        self.marks = []           # (label layout, offset, colour or None)

    def draw(self, painter, position, selections=(), clip=None):
        from PySide6.QtCore import QRectF
        QTextLayout.draw(self, painter, position, list(selections), clip if clip is not None else QRectF())
        if not self.marks:
            return
        ink = painter.pen().color()
        for label, offset, color in self.marks:
            painter.save()
            painter.setPen(color if color is not None else ink)
            label.draw(painter, QPointF(position) + offset)
            painter.restore()


def paragraph_starts(text):
    """The UTF-16 position where each paragraph begins in the text as the layout holds it."""
    starts, unit = [0], 0
    for char in text:
        unit += 2 if ord(char) >= 0x10000 else 1
        if char == "\n":
            starts.append(unit)
    return starts


def lay_out(item, layout, width, line_spacing):
    """Lays the lines out with each list paragraph indented, and adds the marks. Returns the layout."""
    text = str(item.get("text", ""))
    entries = paragraphs(item)
    starts = paragraph_starts(text)
    marks = labels(entries)
    firsts, apart = {}, float(item.get("para_spacing", 0) or 0)
    layout.beginLayout()
    y = 0.0
    while True:
        line = layout.createLine()
        if not line.isValid():
            break
        number = max(0, bisect.bisect_right(starts, line.textStart()) - 1)
        value = entries[number] if number < len(entries) else None
        left = indents(item, value)[0] if value else 0.0
        if apart and line.textStart() and line.textStart() == starts[number] and not (value and value.get("cont")):
            y += apart
        line.setLineWidth(max(1.0, width - left))
        line.setPosition(QPointF(left, y))
        if value and number not in firsts:
            firsts[number] = line.lineNumber()
        y += max(line.height() * 0.55, line.height() + line_spacing)
    layout.endLayout()
    if isinstance(layout, ListLayout):
        base = layout.font()
        python_starts = [0]
        for index, char in enumerate(text):
            if char == "\n":
                python_starts.append(index + 1)
        for number, row in firsts.items():
            value, label = entries[number], marks[number]
            if not label:
                continue
            line = layout.lineAt(row)
            mark = QTextLayout(label, mark_font(item, base, value))
            option = QTextOption()
            option.setWrapMode(QTextOption.WrapMode.NoWrap)
            mark.setTextOption(option)
            mark.beginLayout()
            mark_line = mark.createLine()
            mark_line.setLineWidth(10000)
            mark.endLayout()
            text_x = line.cursorToX(line.textStart())[0]
            hang = indents(item, value)[1]
            gap = float(item.get("font", 36) or 36) * .2
            x = text_x - hang
            if mark_line.naturalTextWidth() > hang - gap:       # a wide number ends just before the text
                x = text_x - gap - mark_line.naturalTextWidth()
            offset = QPointF(x, line.y() + line.ascent() - mark_line.ascent())
            layout.marks.append((mark, offset, mark_color(item, value, python_starts[number])))
    return layout


# ----- in the box being typed in -----------------------------------------------------------------------------
import json as _json
import re as _re

from PySide6.QtGui import QTextBlockFormat, QTextCursor, QTextFormat

PROPERTY = QTextFormat.Property.UserProperty + 41
AUTO_BULLET = _re.compile(r"^([-*•–])\s$")
AUTO_NUMBER = _re.compile(r"^(\d{1,3}|[aAiI])([.)])\s$")


def block_entry(block):
    raw = block.blockFormat().property(PROPERTY)
    if not raw:
        return None
    try:
        return entry(_json.loads(raw))
    except (TypeError, ValueError):
        return None


def editor_entries(editor):
    out, block = [], editor.document().firstBlock()
    while block.isValid():
        out.append(block_entry(block))
        block = block.next()
    return out


def _unit(editor):
    """(the box's text size in slide px, slide px to editor px across)"""
    return getattr(editor, "_list_unit", (36.0, 1.0))


def set_block(editor, block, value):
    """Puts a block in the list (or takes it out), with the indent that goes with it."""
    value = entry(value)
    cursor = QTextCursor(block)
    form = QTextBlockFormat()
    font, scale_x = _unit(editor)
    form.setProperty(PROPERTY, _json.dumps(value) if value else "")
    form.setLeftMargin(indents({"font": font}, value)[0] * scale_x if value else 0.0)
    form.setTextIndent(0.0)
    cursor.mergeBlockFormat(form)


def apply_to_editor(editor, item, scale_x):
    """The item's lists onto the editor's blocks (when typing starts, or the box is zoomed)."""
    editor._list_unit = (float(item.get("font", 36) or 36), scale_x)
    entries = paragraphs(item)
    block, number = editor.document().firstBlock(), 0
    while block.isValid():
        value = entries[number] if number < len(entries) else None
        if value or block_entry(block):
            set_block(editor, block, value)
        block, number = block.next(), number + 1


def selected_blocks(editor):
    cursor = editor.textCursor()
    document = editor.document()
    first = document.findBlock(cursor.selectionStart())
    last = document.findBlock(cursor.selectionEnd())
    blocks, block = [], first
    while block.isValid():
        blocks.append(block)
        if block == last:
            break
        block = block.next()
    return blocks


def change_level(editor, step):
    """Tab / Shift+Tab on list paragraphs: one level deeper or shallower. True if anything moved."""
    blocks = [block for block in selected_blocks(editor) if block_entry(block)]
    if not blocks:
        return False
    cursor = editor.textCursor()
    cursor.beginEditBlock()
    for block in blocks:
        value = block_entry(block)
        value["lvl"] = max(0, min(LEVELS - 1, value["lvl"] + step))
        value.pop("indent", None)
        set_block(editor, block, value)
    cursor.endEditBlock()
    return True


def key_press(editor, event):
    """List keys of the typing box: True when the key was used here."""
    from PySide6.QtCore import Qt
    key, mods = event.key(), event.modifiers()
    cursor = editor.textCursor()
    block = cursor.block()
    value = block_entry(block)
    if key == Qt.Key.Key_Backtab or (key == Qt.Key.Key_Tab and mods & Qt.KeyboardModifier.ShiftModifier):
        return change_level(editor, -1)
    if key == Qt.Key.Key_Tab and not mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
        return change_level(editor, 1)
    if value is None:
        return False
    if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not mods & Qt.KeyboardModifier.ShiftModifier:
        if not block.text().strip():
            # Enter on an empty item: one level out, or out of the list.
            cursor.beginEditBlock()
            if value["lvl"] > 0:
                value["lvl"] -= 1
                set_block(editor, block, value)
            else:
                set_block(editor, block, None)
            cursor.endEditBlock()
            return True
        return False
    if key == Qt.Key.Key_Backspace and not cursor.hasSelection() and cursor.positionInBlock() == 0:
        # Backspace at the start of an item takes its mark away first.
        set_block(editor, block, None)
        return True
    return False


def after_key(editor, event):
    """AutoCorrect as in PowerPoint: "- " or "1. " typed at the start of a line starts a list."""
    if event.text() != " ":
        return
    cursor = editor.textCursor()
    block = cursor.block()
    if block_entry(block) is not None or cursor.hasSelection():
        return
    typed = block.text()[:cursor.positionInBlock()]
    value = None
    match = AUTO_BULLET.match(typed)
    if match:
        value = {"kind": "bullet", "lvl": 0}
        if match.group(1) not in ("-", "*"):
            value["char"] = match.group(1)
    else:
        match = AUTO_NUMBER.match(typed)
        if match:
            mark, close = match.groups()
            if mark.isdigit():
                scheme, start = "arabic", int(mark)
            elif mark in "iI":
                scheme, start = "roman" + ("Uc" if mark == "I" else "Lc"), 1
            else:
                scheme, start = "alpha" + ("Uc" if mark == "A" else "Lc"), 1
            value = {"kind": "number", "lvl": 0, "scheme": scheme + ("ParenR" if close == ")" else "Period"),
                     "start": start}
    if value is None:
        return
    # Its own undo step: Ctrl+Z gives back the "- " as typed.
    cursor.beginEditBlock()
    cursor.setPosition(block.position())
    cursor.setPosition(block.position() + len(typed), QTextCursor.MoveMode.KeepAnchor)
    cursor.removeSelectedText()
    set_block(editor, block, value)
    cursor.endEditBlock()


def after_paste(editor, first_number, last_number):
    """Pasted lines that begin with "- ", "• " or "1. " become list items, their marks taken off."""
    document = editor.document()
    cursor = editor.textCursor()
    cursor.beginEditBlock()
    for number in range(first_number, last_number + 1):
        block = document.findBlockByNumber(number)
        if not block.isValid() or block_entry(block) is not None:
            continue
        text = block.text()
        match = _re.match(r"^(\s*)([-*•–▪◦])\s+", text) or _re.match(r"^(\s*)(\d{1,3})([.)])\s+", text)
        if not match:
            continue
        depth = len(match.group(1).expandtabs(4)) // 4
        if match.re.pattern.startswith("^(\\s*)(\\d"):
            value = {"kind": "number", "lvl": depth, "scheme": "arabicParenR" if match.group(3) == ")" else "arabicPeriod",
                     "start": int(match.group(2))}
        else:
            value = {"kind": "bullet", "lvl": depth}
            if match.group(2) not in "-*":
                value["char"] = match.group(2)
        edit = QTextCursor(block)
        edit.setPosition(block.position() + match.end(), QTextCursor.MoveMode.KeepAnchor)
        edit.removeSelectedText()
        set_block(editor, block, value)
    cursor.endEditBlock()


def paint_editor_marks(editor):
    """The marks beside the list paragraphs of the typing box."""
    from PySide6.QtGui import QPainter
    document = editor.document()
    entries = editor_entries(editor)
    if not any(entries):
        return
    marks = labels(entries)
    painter = QPainter(editor.viewport())
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    font_px, scale_x = _unit(editor)
    offset = QPointF(-editor.horizontalScrollBar().value(), -editor.verticalScrollBar().value())
    block, number = document.firstBlock(), 0
    while block.isValid():
        value, label = entries[number], marks[number]
        if value and label and block.layout() is not None and block.layout().lineCount():
            line = block.layout().lineAt(0)
            char = QTextCursor(block).charFormat()
            base = char.font() if char.font().pixelSize() > 0 else editor.font()
            font = mark_font({}, base, value)
            mark = QTextLayout(label, font)
            mark.beginLayout()
            mark_line = mark.createLine()
            mark_line.setLineWidth(10000)
            mark.endLayout()
            text_x = block.layout().position().x() + line.cursorToX(line.textStart())[0]
            hang = indents({"font": font_px}, value)[1] * scale_x
            gap = font_px * .2 * scale_x
            x = text_x - hang
            if mark_line.naturalTextWidth() > hang - gap:
                x = text_x - gap - mark_line.naturalTextWidth()
            y = block.layout().position().y() + line.y() + line.ascent() - mark_line.ascent()
            ink = QColor(value["color"]) if value.get("color") else char.foreground().color() \
                if char.foreground().style() != 0 else editor.palette().text().color()
            painter.setPen(ink)
            mark.draw(painter, QPointF(x, y) + offset)
        block, number = block.next(), number + 1
    painter.end()
