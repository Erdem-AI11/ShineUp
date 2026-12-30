"""Code boxes on the slide canvas: adding one, typing in it, and the lines the show points at."""
from PySide6.QtGui import QTextCursor

from app.code_items import fitted_box, focus_parts, new_code


class CanvasCodeMixin:
    code_editor = None

    def add_code(self, text="", lang="python", x=None, y=None, look="dark"):
        """New code about a place, or in the middle; an empty one opens for typing."""
        self.finish_inline_edit()
        self.push_history()
        wide, tall = fitted_box(text, self.slide_w, self.slide_h) if text else (min(520, self.slide_w * .8), min(260, self.slide_h * .6))
        x = (self.slide_w if x is None else 2 * x) / 2 - wide / 2
        y = (self.slide_h if y is None else 2 * y) / 2 - tall / 2
        item = new_code(max(0, min(self.slide_w - wide, x)), max(0, min(self.slide_h - tall, y)), wide, tall, text, lang, look)
        self.items.append(item)
        self.draw_tool = None
        self.set_selection([len(self.items) - 1])
        self.previewChanged.emit()
        if not text:
            self.start_code_edit(len(self.items) - 1)
        return item

    def code_writing(self):
        """The code object being typed in, or None."""
        return self.code_editor.item if self.code_editor is not None else None

    def start_code_edit(self, index, point=None):
        from app.widgets.code_edit import SlideCodeEdit
        self.finish_inline_edit()
        if self.code_editor is None:
            self.code_editor = SlideCodeEdit(self)
            self.code_editor.finished.connect(self.leave_code_edit)
            self.code_editor.textChanged.connect(self.code_typed)
            self.code_editor.verticalScrollBar().valueChanged.connect(lambda _: self.update())      # the line numbers go along
        editor = self.code_editor
        self.code_before = None
        editor.open(self.items[index])
        editor.place(self.width() / self.slide_w)
        editor.show()
        editor.setFocus()
        if point is None:
            editor.moveCursor(QTextCursor.MoveOperation.End)
        else:
            editor.setTextCursor(editor.cursorForPosition(editor.mapFrom(self, point)))
        self.update()

    def follow_code(self):
        """The box being written in was moved or made larger: the letters go along."""
        if self.code_writing() is not None:
            self.code_editor.place(self.width() / self.slide_w)

    def code_typed(self):
        editor = self.code_editor
        if editor.closing or editor.item is None:
            return
        text = editor.toPlainText()
        if text == editor.item.get("text"):
            return
        if self.code_before is None:
            self.push_history()                      # all that is typed in one go is one step back
            self.code_before = True
        editor.item["text"] = text
        editor.place(self.width() / self.slide_w)
        self.update()

    def finish_code_edit(self):
        editor = self.code_editor
        if editor is None or editor.item is None or editor.closing:
            return
        editor.closing = True
        item, editor.item = editor.item, None
        editor.hide()
        editor.closing = False
        self.update()                                # an empty box stays: it was put there on purpose
        self.previewChanged.emit()

    def leave_code_edit(self):
        self.finish_code_edit()
        self.setFocus()

    def code_focus(self, item):
        """How far the show has come through the parts of the code it points at (0: all of it is plain)."""
        steps = focus_parts(item)
        if not steps or self.shape_target is not None or self.entry_step is None and self.entry_clock is None:
            return 0.0
        done = 0.0
        for number in range(len(steps)):
            entry = self.entry_plan.get(("code", id(item), number))
            if entry is None:
                break
            step, start, duration = entry
            if self.entry_clock is not None:
                share = (self.entry_clock - start) / duration
            elif step != self.entry_step:
                share = 1.0 if step < self.entry_step else 0.0
            elif self.shape_animation.state() == self.shape_animation.State.Running:
                share = (self.shape_animation.currentValue() - start) / duration
            else:
                share = 1.0
            done += max(0.0, min(1.0, share))
        return done
