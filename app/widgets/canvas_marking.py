"""Text highlighter: drag over the writing in a text box, like a marker pen, and the letters you
pass over get a highlight in the chosen colour. Dragging again over a highlight in the same colour
takes it off. A plain click marks the word under the pointer."""
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor

from app.rich_text import run_value, set_run_key


def _python_index(text, utf16):
    """Qt counts UTF-16 units; runs count Python characters."""
    count = 0
    for index, char in enumerate(text):
        if count >= utf16:
            return index
        count += 2 if ord(char) > 0xFFFF else 1
    return len(text)


class TextMarkMixin:
    text_mark = None

    def text_mark_target(self, x, y):
        """The topmost visible, unlocked text box under the point (or -1)."""
        for index in range(len(self.items) - 1, -1, -1):
            item = self.items[index]
            if item.get("type", "text") != "text" or item.get("countdown") or item.get("hidden") or self.layer_locked(index):
                continue
            if item["x"] - 4 <= x <= item["x"] + item["w"] + 4 and item["y"] - 4 <= y <= item["y"] + item["h"] + 4:
                return index
        return -1

    def text_char_at(self, item, x, y):
        """The character position in item["text"] nearest to the point."""
        layout = self.text_layout(item)
        local = QPointF(x - item["x"], y - item["y"])
        count = layout.lineCount()
        if not count:
            return 0
        line = layout.lineAt(count - 1)
        for row in range(count):
            candidate = layout.lineAt(row)
            if local.y() < candidate.y() + candidate.height():
                line = candidate
                break
        return _python_index(item.get("text", ""), line.xToCursor(local.x()))

    def word_around(self, text, index):
        start = end = max(0, min(index, len(text)))
        while start > 0 and text[start - 1].isalnum():
            start -= 1
        while end < len(text) and text[end].isalnum():
            end += 1
        return start, end

    def start_text_mark(self, x, y):
        index = self.text_mark_target(x, y)
        if index < 0:
            return False
        item = self.items[index]
        anchor = self.text_char_at(item, x, y)
        color = QColor(self.pen_settings["text highlight"]["color"]).name()
        self.text_mark = {"item": item, "anchor": anchor, "runs": [list(r[:2]) + [dict(r[2])] for r in item.get("runs") or []],
                          "color": color, "erase": None, "moved": False, "recorded": False}
        return True

    def apply_text_mark(self, start, end):
        mark = self.text_mark
        item = mark["item"]
        text = item.get("text", "")
        original = mark["runs"]
        if end <= start:
            item["runs"] = [list(r[:2]) + [dict(r[2])] for r in original]
            self.update()
            return
        if mark["erase"] is None:
            # Marking over what already carries this colour takes it off instead.
            mark["erase"] = all(run_value(original, len(text), i, "highlight") == mark["color"]
                                for i in range(start, end) if not text[i].isspace()) and any(
                not text[i].isspace() for i in range(start, end))
        if not mark["recorded"]:
            item["runs"] = original
            self.push_history()
            mark["recorded"] = True
        runs = set_run_key(original, len(text), start, end, "highlight", None if mark["erase"] else mark["color"])
        if runs:
            item["runs"] = runs
        else:
            item.pop("runs", None)
        self.update()

    def update_text_mark(self, x, y):
        mark = self.text_mark
        item = mark["item"]
        if item not in self.items:
            self.text_mark = None
            return
        position = self.text_char_at(item, x, y)
        start, end = sorted((mark["anchor"], position))
        if end > start:
            mark["moved"] = True
        self.apply_text_mark(start, end)

    def finish_text_mark(self):
        mark, self.text_mark = self.text_mark, None
        if mark is None or mark["item"] not in self.items:
            return
        if not mark["moved"]:
            self.text_mark = mark
            self.apply_text_mark(*self.word_around(mark["item"].get("text", ""), mark["anchor"]))
            self.text_mark = None
        self.update()
        self.selectionChanged.emit(self.selected)
