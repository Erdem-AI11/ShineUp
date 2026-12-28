"""The name wheel in the editor: its button on the insert bar and its window."""
from copy import deepcopy

from app.charts import theme_chart_colors
from app.core import msg
from app.wheel import clean_names, new_wheel, put_names


class EditorWheelMixin:
    def add_canvas_wheel(self):
        """The window with the names used last, so a class is written only once."""
        canvas = self.slide_canvas
        canvas.finish_inline_edit()
        t = self.chart_theme()
        side = min(canvas.slide_w, canvas.slide_h) * .86
        item = new_wheel(self.settings.get("wheel_names") or [], (canvas.slide_w - side) / 2, (canvas.slide_h - side) / 2, side,
                         theme_chart_colors(t) if self.design_pages[self.design_index].get("theme") else None, t["body_font"])
        values = self.ask_wheel(item, True)
        if not values:
            return False
        canvas.push_history()
        self.dress_wheel(item, values)
        canvas.items.append(item)
        canvas.draw_tool = None
        canvas.set_selection([len(canvas.items) - 1])
        self.wheel_changed()
        return True

    def edit_canvas_wheel(self, index=None):
        canvas = self.slide_canvas
        index = canvas.selected if index is None else index
        if not 0 <= index < len(canvas.items) or canvas.items[index].get("type") != "wheel" or canvas.layer_locked(index):
            return False
        values = self.ask_wheel(canvas.items[index], False)
        if not values:
            return False
        canvas.push_history()
        fresh = deepcopy(canvas.items[index])
        self.dress_wheel(fresh, values)
        canvas.items[index] = fresh
        self.wheel_changed()
        return True

    def build_wheel_button(self, make_row):
        self.wheel_button = make_row(self.make_button(msg("Edit names"), "secondary", lambda: self.edit_canvas_wheel()), "wheel")
        self.wheel_button.hide()
        return self.wheel_button

    def refresh_wheel_button(self, item):
        self.wheel_button.setVisible(item is not None and item.get("type") == "wheel" and not self.slide_canvas.draw_tool)
        self.wheel_button.setEnabled(bool(item and not item.get("locked")))

    def ask_wheel(self, item, fresh):
        from app.widgets.wheel_window import WheelWindow
        window = self._wheel_window = WheelWindow(self, item, fresh)
        try:
            return window.values() if window.exec() else None
        finally:
            self._wheel_window = None
            window.deleteLater()

    def dress_wheel(self, item, values):
        put_names(item, values["names"])
        item.update(remove=values["remove"], sound=values["sound"])
        if clean_names(self.settings.get("wheel_names")) != item["names"]:
            self.settings["wheel_names"] = item["names"]
            self.save_settings()

    def wheel_changed(self):
        canvas = self.slide_canvas
        canvas.update()
        canvas.previewChanged.emit()
        canvas.selectionChanged.emit(canvas.selected)
        self.refresh_layer_list()
        self.show_inspector_page(0)
        self.queue_thumbnail()
        canvas.setFocus()
