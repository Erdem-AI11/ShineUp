"""x² and H₂O in the text boxes: letters that stand high or low (the run key "script", "up" or "down").

While a text is written its editor holds the formats, and what it shows is what is kept: app/rich_text.py puts them on the
slide. A formula of its own is an object of the slide (`shape` "formula", app/formula.py) and is opened from here."""
from PySide6.QtCore import QPoint
from PySide6.QtGui import QColor, QFont, QTextCharFormat, QTextCursor

from app.rich_text import set_run_key, strip_run_key

PLACE = QTextCharFormat.VerticalAlignment
PLACES = {"up": PLACE.AlignSuperScript, "down": PLACE.AlignSubScript}
NAMES = {place: name for name, place in PLACES.items()}


def show_scripts(editor, item):
    """The high and low letters of a text box in the editor that has just been opened on it."""
    text = item.get("text", "")
    for start, end, style in item.get("runs") or []:
        if style.get("script") in PLACES:
            cursor = QTextCursor(editor.document())
            cursor.setPosition(len(text[:start].encode("utf-16-le")) // 2)
            cursor.setPosition(len(text[:end].encode("utf-16-le")) // 2, QTextCursor.MoveMode.KeepAnchor)
            form = QTextCharFormat()
            form.setVerticalAlignment(PLACES[style["script"]])
            cursor.mergeCharFormat(form)
    editor.document().clearUndoRedoStacks()


def keep_scripts(editor, item):
    """What stands high or low in the editor, into the text box."""
    runs, text, at = strip_run_key(item.get("runs"), "script"), item.get("text", ""), 0
    block = editor.document().begin()
    while block.isValid():
        walk = block.begin()
        while not walk.atEnd():
            part = walk.fragment()
            long, name = len(part.text()), NAMES.get(part.charFormat().verticalAlignment())
            if name:
                runs = set_run_key(runs, len(text), at, at + long, "script", name)
            at += long
            walk += 1
        at += 1
        block = block.next()
    if runs:
        item["runs"] = runs
    else:
        item.pop("runs", None)


LOOKS = ("bold", "italic", "underline", "strikeout", "color")


def look_of(form):
    return {"bold": form.fontWeight() >= 600, "italic": form.fontItalic(), "underline": form.fontUnderline(),
            "strikeout": form.fontStrikeOut(), "color": form.foreground().color().name()}


def show_looks(editor, item):
    """Words with a look of their own, over the look of the whole box."""
    text = item.get("text", "")
    if editor.toPlainText() != text:
        return
    for start, end, style in item.get("runs") or []:
        if any(key in style for key in LOOKS):
            cursor = QTextCursor(editor.document())
            cursor.setPosition(len(text[:start].encode("utf-16-le")) // 2)
            cursor.setPosition(len(text[:end].encode("utf-16-le")) // 2, QTextCursor.MoveMode.KeepAnchor)
            cursor.mergeCharFormat(look_form({key: style[key] for key in LOOKS if key in style}))


def look_form(style):
    form = QTextCharFormat()
    if "bold" in style:
        form.setFontWeight(QFont.Weight.Bold if style["bold"] else QFont.Weight.Normal)
    if "italic" in style:
        form.setFontItalic(bool(style["italic"]))
    if "underline" in style:
        form.setFontUnderline(bool(style["underline"]))
    if "strikeout" in style:
        form.setFontStrikeOut(bool(style["strikeout"]))
    if "color" in style:
        form.setForeground(QColor(style["color"]))
    return form


def keep_looks(editor, item):
    """What differs from the box in the editor, into the text box."""
    base = getattr(editor, "base_look", None)
    if base is None:
        return
    runs, text, at = item.get("runs") or [], item.get("text", ""), 0
    for key in LOOKS:
        runs = strip_run_key(runs, key)
    block = editor.document().begin()
    while block.isValid():
        walk = block.begin()
        while not walk.atEnd():
            part = walk.fragment()
            words = part.text()
            long = len(words.encode("utf-16-le", "surrogatepass")) // 2
            start = len(text.encode("utf-16-le")[:at * 2].decode("utf-16-le", "ignore"))
            end = len(text.encode("utf-16-le")[:(at + long) * 2].decode("utf-16-le", "ignore"))
            for key, value in look_of(part.charFormat()).items():
                if value != base[key]:
                    runs = set_run_key(runs, len(text), start, end, key, value)
            at += long
            walk += 1
        at += 1
        block = block.next()
    if runs:
        item["runs"] = runs
    else:
        item.pop("runs", None)


class ScriptMixin:
    def words_marked(self):
        return self.inline_editor is not None and self.inline_editor.textCursor().hasSelection()

    def marked_look(self):
        """How all the marked letters look; a look only some of them have counts as not there."""
        cursor = self.inline_editor.textCursor()
        first, last = cursor.selectionStart(), cursor.selectionEnd()
        shown = []
        block = self.inline_editor.document().findBlock(first)
        while block.isValid() and block.position() < last:
            walk = block.begin()
            while not walk.atEnd():
                part = walk.fragment()
                if part.position() < last and part.position() + part.length() > first:
                    shown.append(look_of(part.charFormat()))
                walk += 1
            block = block.next()
        return {key: all(look[key] for look in shown) if key != "color" else shown[0][key] for key in LOOKS} if shown else {}

    def set_marked_look(self, key, value):
        """Only the marked letters become bold, slanted, coloured…"""
        self.inline_editor.mergeCurrentCharFormat(look_form({key: value}))
        self.inline_editor.setFocus()
        self.looksChanged.emit()

    def script_here(self):
        """"up", "down" or "": how the letters at the caret stand, or all those of the chosen text."""
        editor = self.inline_editor
        if editor is not None:
            return NAMES.get(editor.currentCharFormat().verticalAlignment(), "")
        return ""

    def set_script(self, name):
        """The marked letters, or those typed next, go up or down; asked for again they come back to the line."""
        if self.inline_editor is None:
            item = self.items[self.selected] if 0 <= self.selected < len(self.items) and not self.selection_group else None
            if item is None or item.get("type", "text") != "text" or self.layer_locked(self.selected) or item.get("countdown"):
                return
            self.start_inline_edit(item, QPoint(0, 0))
            self.inline_editor.moveCursor(QTextCursor.MoveOperation.End)
        editor = self.inline_editor
        form = QTextCharFormat()
        form.setVerticalAlignment(PLACE.AlignNormal if self.script_here() == name else PLACES[name])
        editor.mergeCurrentCharFormat(form)
        editor.setFocus()
        self.scriptChanged.emit(self.script_here())

    # ----- a formula on the slide ------------------------------------------------------------------------------
    def add_formula(self, text, colour, x=None, y=None):
        from app.formula import size_for
        self.push_history()
        wide, high = size_for(text, 56)
        fit = min(1.0, self.slide_w * .9 / wide, self.slide_h * .8 / high)
        wide, high = wide * fit, high * fit
        x, y = self.slide_w / 2 if x is None else x, self.slide_h / 2 if y is None else y
        self.items.append({"type": "shape", "shape": "formula", "formula": text, "role": "title", "x": x - wide / 2, "y": y - high / 2,
                           "w": wide, "h": high, "font": 36, "color": colour, "opacity": 100})
        self.selected = len(self.items) - 1
        self.guides = []
        self.update()
        self.selectionChanged.emit(self.selected)

    def change_formula(self, item, text):
        """Another formula in its place: its letters stay as large as they were, its left edge and middle where they were."""
        from app.formula import letters_of, size_for
        self.push_history()
        size, stretch = letters_of(item), item["w"] / max(1.0, size_for(item["formula"], letters_of(item))[0])
        middle = item["y"] + item["h"] / 2
        wide, high = size_for(text, size)
        item.update(formula=text, w=wide * stretch, h=high, y=middle - high / 2)
        self.update()
        self.selectionChanged.emit(self.selected)
