"""Ready-made diagrams in the editor: a new one, and one on the slide opened again."""
import uuid

from PySide6.QtGui import QColor

from app import diagrams
from app.core import msg


class EditorDiagramMixin:
    def add_canvas_diagram(self):
        """The window; the words of a chosen text box are taken as its first list."""
        canvas = self.slide_canvas
        canvas.finish_inline_edit()
        chosen = canvas.items[canvas.selected] if 0 <= canvas.selected < len(canvas.items) and not canvas.selection_group else {}
        words = chosen.get("text", "") if chosen.get("type") == "text" and not chosen.get("countdown") else ""
        w, h = canvas.slide_w, canvas.slide_h
        box = (w * .09, h * .24, w * .82, h * .64)
        made = self.ask_diagram("process", diagrams.read_lines(words) if "\n" in words else [], box, ())
        if not made:
            return False
        canvas.push_history()
        self.put_diagram(made, len(canvas.items), uuid.uuid4().hex)
        return True

    def edit_canvas_diagram(self):
        canvas = self.slide_canvas
        canvas.finish_inline_edit()
        indices = canvas.diagram_parts()
        if not indices or any(canvas.layer_locked(i) for i in indices):
            return False
        before = [canvas.items[i] for i in indices]
        made = self.ask_diagram(before[0]["diagram"]["kind"], diagrams.lines_of(before), diagrams.room(before), before)
        if not made or any(all(one is not item for one in canvas.items) for item in before):
            return False
        canvas.push_history()
        group = before[0]["group"]
        canvas.items = [item for i, item in enumerate(canvas.items) if i not in indices]
        self.put_diagram(made, indices[0], group)
        return True

    def fill_diagram_place(self, index):
        """A picture for an empty place on the slide; several chosen at once fill the empty ones after it as well."""
        from app.widgets.diagram_window import ask_pictures
        canvas = self.slide_canvas
        place = canvas.items[index]
        paths = ask_pictures(self)
        if not paths or all(one is not place for one in canvas.items):
            return False
        group = place.get("group")
        free = [n for n, one in enumerate(canvas.items) if diagrams.empty_place(one) and (one is place or group and one.get("group") == group)
                and one["diagram"]["picture"] >= place["diagram"]["picture"] and not canvas.layer_locked(n)]
        free.sort(key=lambda n: canvas.items[n]["diagram"]["picture"])
        filled = [(n, diagrams.pictured(canvas.items[n], path)) for n, path in zip(free, paths)]
        filled = [(n, item) for n, item in filled if item]
        if not filled:
            return False
        canvas.finish_inline_edit()
        canvas.push_history()
        for n, item in filled:
            was = canvas.items[n]
            item.update({key: was[key] for key in ("group", "uid", "anims", *(key for key in was if key.startswith("entry_")), "hidden", "name", "rotation") if key in was})
            canvas.items[n] = item
        canvas.update()
        canvas.selectionChanged.emit(canvas.selected)
        self.refresh_layer_list()
        return True

    def diagram_theme(self):
        """The slide's theme, or one made for its colour when that was changed by hand: the words must be readable."""
        from app.themes import derived_theme
        look, ground = self.chart_theme(), QColor(self.slide_canvas.background)
        return look if abs(QColor(look["background"]).lightnessF() - ground.lightnessF()) < .25 else derived_theme(ground)

    def put_diagram(self, items, at, group):
        canvas = self.slide_canvas
        canvas.draw_tool = None
        if len(items) > 1:
            for item in items:
                item["group"] = group
        canvas.items[at:at] = items
        canvas.selection_group = []
        canvas.set_selection(range(at, at + len(items)))
        self.refresh_layer_list()

    def ask_diagram(self, kind, lines, box, before):
        from app.widgets.diagram_window import DiagramWindow
        window = self._diagram_window = DiagramWindow(self, kind, lines, box, before)
        try:
            return window.items if window.exec() else None
        finally:
            self._diagram_window = None
            window.renderer.deleteLater()
            window.deleteLater()

    def build_diagram_button(self, make_row):
        self.diagram_button = make_row(self.make_button(msg("Edit diagram"), "secondary", lambda: self.edit_canvas_diagram()), "diagram")
        self.diagram_button.hide()
        return self.diagram_button

    def refresh_diagram_button(self):
        canvas = self.slide_canvas
        parts = canvas.diagram_parts()
        self.diagram_button.setVisible(bool(parts) and not canvas.draw_tool)
        self.diagram_button.setEnabled(not any(canvas.layer_locked(i) for i in parts))
