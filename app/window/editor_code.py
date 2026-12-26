"""Code boxes in the editor: the Code button on the insert bar, a dropped code file, the settings in the panel."""
import time
from pathlib import Path

from PySide6.QtGui import QColor

from app.code_colours import LANGUAGES, SUFFIXES, read_code
from app.code_items import LOOKS


class EditorCodeMixin:
    code_step = None                 # (object, setting, when): one undo for a run of small steps

    def build_code_panel(self):
        from app.widgets.code_panel import CodePanel
        self.code_panel = CodePanel()
        self.code_panel.changed.connect(self.change_code)
        self.code_panel.hide()
        return self.code_panel

    def code_language(self):
        """The language of the last code box, so the next one starts in it."""
        chosen = self.settings.get("code_language")
        return chosen if chosen in LANGUAGES else "python"

    def add_canvas_code(self, x=None, y=None):
        canvas = self.slide_canvas
        canvas.draw_tool = None
        self.close_look_drawers()
        canvas.add_code("", self.code_language(), x, y)
        self.show_inspector_page(0)
        self.refresh_layer_list()

    def drop_code_file(self, path, x, y):
        """A code file dropped on the slide. It is read as text, never run."""
        text = read_code(path)
        if text is None:
            from PySide6.QtWidgets import QMessageBox
            from app.core import msg
            QMessageBox.information(self, msg("Code"), msg("“{0}” is too large or is not a text file.", Path(path).name))
            return
        if text.strip():
            self.slide_canvas.add_code(text, SUFFIXES.get(Path(path).suffix.lower(), "text"), x, y)
            self.show_inspector_page(0)
            self.queue_thumbnail()

    def selected_code(self):
        canvas = self.slide_canvas
        if canvas.selection_group or canvas.draw_tool or not 0 <= canvas.selected < len(canvas.items):
            return None
        item = canvas.items[canvas.selected]
        return item if item.get("type") == "code" else None

    def refresh_code_panel(self):
        item = self.selected_code()
        self.code_panel.setVisible(item is not None)
        if item is not None:
            self.code_panel.show_item(item)

    def change_code(self, changes):
        item, canvas = self.selected_code(), self.slide_canvas
        if item is None or item.get("locked") or all(item.get(key) == value for key, value in changes.items()):
            return
        step, now = (id(item), next(iter(changes))), time.monotonic()
        if self.code_step is None or self.code_step[:2] != step or now - self.code_step[2] > 1.2:
            canvas.push_history()
        self.code_step = (*step, now)
        item.update(changes)
        if "look" in changes:
            item["color"] = QColor(LOOKS[item["look"]]["ink"])
        if "lang" in changes:
            self.settings["code_language"] = item["lang"]
            self.save_settings()
        if canvas.code_writing() is item:
            canvas.code_editor.colours.inks, canvas.code_editor.colours.text = LOOKS[item["look"]], None
            ink = LOOKS[item["look"]]["ink"]
            canvas.code_editor.setStyleSheet(f"QTextEdit {{background:transparent;border:0;padding:0;color:{ink};}}")
            canvas.code_editor.place(canvas.width() / canvas.slide_w)
            canvas.code_editor.colours.rehighlight()
        canvas.update()
        canvas.previewChanged.emit()
        self.queue_thumbnail()
