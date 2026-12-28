"""The word cloud in the editor: its button on the insert bar and its window."""
import uuid
from copy import deepcopy

from app.charts import theme_chart_colors
from app.core import msg
from app.word_cloud import COLORS, new_cloud


class EditorCloudMixin:
    def cloud_colors(self):
        return theme_chart_colors(self.chart_theme()) if self.design_pages[self.design_index].get("theme") else list(COLORS)

    def add_canvas_cloud(self):
        canvas = self.slide_canvas
        canvas.finish_inline_edit()
        wide, high = canvas.slide_w * .8, canvas.slide_h * .72
        item = new_cloud((canvas.slide_w - wide) / 2, (canvas.slide_h - high) / 2, wide, high, self.cloud_colors(),
                         self.chart_theme()["body_font"])
        values = self.ask_cloud(item, True)
        if not values:
            return False
        canvas.push_history()
        self.dress_cloud(item, values)
        canvas.items.append(item)
        canvas.draw_tool = None
        canvas.set_selection([len(canvas.items) - 1])
        self.wheel_changed()
        return True

    def edit_canvas_cloud(self, index=None):
        canvas = self.slide_canvas
        index = canvas.selected if index is None else index
        if not 0 <= index < len(canvas.items) or canvas.items[index].get("type") != "cloud" or canvas.layer_locked(index):
            return False
        values = self.ask_cloud(canvas.items[index], False)
        if not values:
            return False
        canvas.push_history()
        fresh = deepcopy(canvas.items[index])
        self.dress_cloud(fresh, values)
        canvas.items[index] = fresh
        self.wheel_changed()
        return True

    @staticmethod
    def dress_cloud(item, values):
        item.update(values)
        if item.get("live"):
            item.setdefault("poll_id", uuid.uuid4().hex)
            item["words"], item["text"] = [], item["question"]

    def build_cloud_button(self, make_row):
        self.cloud_button = make_row(self.make_button(msg("Edit words"), "secondary", lambda: self.edit_canvas_cloud()), "cloud")
        self.cloud_button.hide()
        return self.cloud_button

    def refresh_cloud_button(self, item):
        self.cloud_button.setVisible(item is not None and item.get("type") == "cloud" and not self.slide_canvas.draw_tool)
        self.cloud_button.setEnabled(bool(item and not item.get("locked")))

    def ask_cloud(self, item, fresh):
        from app.widgets.cloud_window import CloudWindow
        window = self._cloud_window = CloudWindow(self, item, fresh, self.slide_canvas.ground_of(item), self.cloud_colors())
        try:
            return window.values() if window.exec() else None
        finally:
            self._cloud_window = None
            window.deleteLater()
