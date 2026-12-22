"""Countdowns in the editor: the Countdown button on the insert bar and the settings in the panel."""
import time
from copy import deepcopy

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QWidgetAction

from app.core import msg, presentation_menu
from app.countdown import apply_settings, fit_box, new_countdown, settings


class EditorCountdownMixin:
    def countdown_menu(self, button):
        from app.widgets.countdown_panel import CountdownSheet
        menu = presentation_menu(button)
        sheet = self.countdown_sheet = CountdownSheet()
        sheet.chosen.connect(lambda seconds: (menu.close(), self.add_canvas_countdown(seconds)))
        sheet.clock.connect(lambda: (menu.close(), self.add_canvas_countdown(clock=True)))
        holder = QWidgetAction(menu)
        holder.setDefaultWidget(sheet)
        menu.addAction(holder)
        def dress():
            menu._theme_is_light = getattr(self, "_theme_is_light", False)     # a menu is a window of its own
            sheet.restyle()
        menu.aboutToShow.connect(dress)
        return menu

    def build_countdown_panel(self):
        from app.widgets.countdown_panel import CountdownPanel
        self.countdown_panel = CountdownPanel()
        self.countdown_panel.changed.connect(self.change_countdown)
        self.countdown_panel.styled.connect(self.style_countdown)
        self.countdown_panel.more_colors.connect(self.pick_countdown_color)
        self.countdown_step = None             # (object, setting, when): one undo for a run of small steps
        return self.countdown_panel

    def add_canvas_countdown(self, seconds=300, clock=False):
        canvas = self.slide_canvas
        canvas.finish_inline_edit()
        canvas.push_history()
        item = canvas.text_item("0:00", canvas.slide_w / 2 - 200, canvas.slide_h / 2 - 80, 400, 160,
                                max(24, round(min(canvas.slide_w, canvas.slide_h) * .26)))
        item["countdown"] = new_countdown(seconds)
        apply_settings(canvas, item, look="plain")
        canvas.items.append(item)
        canvas.draw_tool = None
        canvas.set_selection([len(canvas.items) - 1])
        self.show_inspector_page(0)
        if clock:
            self.countdown_panel._kind(1)
        self.refresh_layer_list()
        canvas.update()
        canvas.previewChanged.emit()
        self.countdown_panel.field.setFocus()

    def selected_countdown(self):
        canvas = self.slide_canvas
        if canvas.selection_group or canvas.draw_tool or not 0 <= canvas.selected < len(canvas.items):
            return None
        item = canvas.items[canvas.selected]
        return item if item.get("countdown") and item.get("type", "text") == "text" else None

    def refresh_countdown_panel(self):
        panel = getattr(self, "countdown_panel", None)
        if panel is None:
            return
        item = self.selected_countdown()
        panel.setVisible(item is not None)
        if item is not None:
            panel.setEnabled(not item.get("locked"))
            panel.show_settings(settings(item), item)

    def change_countdown(self, changes):
        self.edit_countdown(changes, lambda canvas, item: apply_settings(canvas, item, **changes))

    def style_countdown(self, changes):
        def put(canvas, item):
            item.update(changes)
            fit_box(canvas, item)
        self.edit_countdown(changes, put)

    def pick_countdown_color(self):
        from app.color_pick import get_color
        item = self.selected_countdown()
        if item is None or item.get("locked"):
            return
        color = get_color(item.get("color", QColor("#ffffff")), self, msg("Color"))
        if color.isValid():
            self.style_countdown({"color": color})

    def edit_countdown(self, names, change):
        """One change from the panel; a run of small steps of the same setting is one undo."""
        item, canvas = self.selected_countdown(), self.slide_canvas
        if item is None or item.get("locked"):
            return
        step, now = (id(item), *names), time.monotonic()
        if self.countdown_step is None or self.countdown_step[0] != step or now - self.countdown_step[1] > 1.2:
            canvas.push_history()
        self.countdown_step = (step, now)
        item["countdown"] = deepcopy(item["countdown"])        # an undo step may hold the old one
        change(canvas, item)
        self.countdown_panel.show_settings(settings(item), item)
        canvas.update()
        canvas.previewChanged.emit()

    def edit_canvas_countdown(self, index):
        """A double click: the time, ready to be typed over."""
        canvas = self.slide_canvas
        if not 0 <= index < len(canvas.items) or canvas.layer_locked(index):
            return
        if canvas.selected != index or canvas.selection_group:
            canvas.set_selection([index])
        self.show_inspector_page(0)
        self.countdown_panel.field.choose(0)
        self.countdown_panel.field.setFocus()
