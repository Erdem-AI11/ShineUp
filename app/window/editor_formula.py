"""Formulas in the editor: a new one for the slide, and a chosen one opened again."""
from PySide6.QtGui import QColor

from app import formula
from app.core import msg


class EditorFormulaMixin:
    def add_canvas_formula(self):
        from app.themes import derived_theme, theme
        from app.widgets.formula_edit import ask
        canvas = self.slide_canvas
        canvas.finish_inline_edit()
        made = ask(self)
        if made is None:
            return
        page = self.design_pages[self.design_index] if 0 <= self.design_index < len(self.design_pages) else {}
        look = theme(page["theme"]) if page.get("theme") else derived_theme(canvas.background)
        canvas.draw_tool = None
        canvas.add_formula(formula.tidy(made), QColor(look["title"]))
        self.refresh_layer_list()

    def edit_canvas_formula(self, index=None):
        from app.widgets.formula_edit import ask
        canvas = self.slide_canvas
        index = canvas.selected if index is None else index
        if not 0 <= index < len(canvas.items):
            return
        item = canvas.items[index]
        if item.get("shape") != "formula" or canvas.layer_locked(index):
            return
        made = ask(self, item.get("formula", ""))
        if made is not None and any(one is item for one in canvas.items) and formula.tidy(made) != formula.tidy(item.get("formula", "")):
            canvas.change_formula(item, formula.tidy(made))
            self.refresh_layer_list()

    def build_formula_button(self, make_row):
        self.formula_button = make_row(self.make_button(msg("Edit formula"), "secondary", lambda: self.edit_canvas_formula()), "formula")
        self.formula_button.hide()
        return self.formula_button

    def refresh_formula_button(self, item):
        self.formula_button.setVisible(item is not None and item.get("shape") == "formula" and not self.slide_canvas.draw_tool)
        self.formula_button.setEnabled(bool(item and not item.get("locked")))
